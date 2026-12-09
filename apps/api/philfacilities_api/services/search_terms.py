"""Public-only search vocabulary and query suggestions.

``stats.search_terms`` is built by migration 0028 from public facility names,
public source keys, and current geography. It is a read-side projection: a
missing or stale view never breaks search, and it never exposes a restricted
record because its definition starts from the publication gate.
"""

from __future__ import annotations

import re
from contextlib import contextmanager
from difflib import SequenceMatcher

from philfacilities_core.db.materialized_views import refresh_materialized_view
from philfacilities_core.db.models import AdministrativeUnit, Facility
from philfacilities_core.db.search_terms import MV_NAME
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from ..config import get_settings
from .filters import public_facility_index_filter
from .loaders import latest_geographic_release_id
from .search_query import (
    ParsedQuery,
    PlaceMatch,
    normalize_place_name,
    normalize_query,
)

MIN_SUGGESTION_SIMILARITY = 0.55
MAX_PLACE_CANDIDATES = 8
PLACE_CANDIDATES_PER_GRAM = 20
_LEVEL_BOOST = {
    "region": 0.2,
    "province": 0.15,
    "municipality": 0.1,
}


def _place_match_score(name: str, gram: str, level: str | None) -> float:
    cleaned = re.sub(r"\([^)]*\)", "", name).strip().lower()
    # Score both the full name and the administrative-wrapper-stripped name.
    # "Quezon City" must beat the many municipalities simply called "Quezon"
    # when the user typed both words, while "City of Manila" must still match
    # the bare query "manila".
    score = max(
        SequenceMatcher(None, cleaned, gram).ratio(),
        SequenceMatcher(None, normalize_place_name(cleaned), gram).ratio(),
    )
    # When a barangay and a city share a name, the city is almost always the
    # useful search scope. The boost is small enough that a strong barangay
    # match still wins when no higher-level unit has the same name.
    return score + _LEVEL_BOOST.get(level or "", 0.0)


def search_terms_available(session: Session) -> bool:
    return bool(
        session.execute(
            text(
                "SELECT 1 FROM pg_matviews "
                "WHERE schemaname = 'stats' AND matviewname = 'search_terms'"
            )
        ).first()
    )


def refresh_search_terms_mv(session: Session, *, concurrent: bool = True) -> None:
    """Best-effort refresh after a publication commit (see ingest coverage_refresh)."""

    refresh_materialized_view(session, MV_NAME, concurrent=concurrent)


@contextmanager
def facility_trigram_threshold(session: Session):
    """Apply the configured trigram threshold only to facility-search statements.

    Place lookup and did-you-mean rely on the default 0.3 recall, so the stricter
    value is set with ``set_config(..., true)`` (transaction-local) and restored
    before those helpers run. No session-level setting is left behind.
    """

    previous = (
        session.execute(
            text("SELECT current_setting('pg_trgm.similarity_threshold', true)")
        ).scalar()
        or "0.3"
    )
    session.execute(
        text("SELECT set_config('pg_trgm.similarity_threshold', :value, true)"),
        {"value": str(get_settings().search_trigram_threshold)},
    )
    try:
        yield
    finally:
        session.execute(
            text("SELECT set_config('pg_trgm.similarity_threshold', :value, true)"),
            {"value": previous},
        )


def suggest_facilities_by_name(session: Session, parsed: ParsedQuery, limit: int) -> list:
    """Name-first typeahead lookup.

    Substring matching on ``display_name`` is backed by the trigram GIN index and
    is far cheaper than the six-branch relevance plan. If no name matches, retry
    with the trigram operator (the configured threshold) so typos still resolve.
    An empty result is returned to the caller, which then uses the full plan.

    Tokens are escaped before ILIKE; raw user text is never interpolated into SQL.
    """

    tokens = [token for token in parsed.tokens if len(token) >= 3]
    if not tokens:
        return []

    def escape(value: str) -> str:
        return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")

    normalized = normalize_query(" ".join(parsed.tokens))
    score = func.similarity(Facility.display_name, normalized)
    columns = (
        Facility.id,
        Facility.slug,
        Facility.display_name,
        Facility.facility_type,
        score,
    )
    # A true prefix ("manila") is a short btree range scan on the folded name
    # index. Try it before the trigram substring scan.
    prefix_rows = list(
        session.execute(
            select(*columns)
            .where(
                *public_facility_index_filter(),
                func.lower(Facility.display_name).like(f"{escape(normalized)}%", escape="\\"),
            )
            .order_by(Facility.display_name.asc())
            .limit(limit)
        ).all()
    )
    if prefix_rows:
        return prefix_rows

    conditions = list(public_facility_index_filter())
    for token in tokens:
        conditions.append(Facility.display_name.ilike(f"%{escape(token)}%", escape="\\"))
    rows = list(
        session.execute(
            select(*columns)
            .where(*conditions)
            .order_by(score.desc(), Facility.display_name.asc())
            .limit(limit)
        ).all()
    )
    if rows:
        return rows
    # Typo fallback: the % operator uses pg_trgm.similarity_threshold, applied
    # on connection creation by db.py. Still publication-gated.
    return list(
        session.execute(
            select(*columns)
            .where(
                *public_facility_index_filter(),
                Facility.display_name.op("%")(normalized),
            )
            .order_by(score.desc(), Facility.display_name.asc())
            .limit(limit)
        ).all()
    )


def lookup_places(session: Session, parsed: ParsedQuery) -> tuple[PlaceMatch, ...]:
    """Find unambiguous geography names mentioned in a query.

    Candidate n-grams come from the query tokens; each is checked with an
    indexed trigram match against the current geographic release. Ambiguous
    results stay in the parser as suggestions rather than filters.
    """

    tokens = parsed.tokens
    grams: list[str] = []
    for width in range(min(5, len(tokens)), 0, -1):
        for index in range(len(tokens) - width + 1):
            gram = " ".join(tokens[index : index + width])
            if len(gram) >= 4 or (width == 1 and len(gram) >= 3):
                grams.append(gram)
    if not grams:
        return ()

    latest_release = latest_geographic_release_id()
    found: dict[str, PlaceMatch] = {}
    for gram in grams[:20]:
        rows = session.execute(
            select(
                AdministrativeUnit.psgc_code,
                AdministrativeUnit.name,
                AdministrativeUnit.geographic_level,
                func.similarity(AdministrativeUnit.name, gram).label("score"),
            )
            .where(
                AdministrativeUnit.release_id == latest_release,
                AdministrativeUnit.name.op("%")(gram),
            )
            .order_by(text("score DESC"))
            .limit(PLACE_CANDIDATES_PER_GRAM)
        ).all()
        for code, name, level, _raw_score in rows:
            if not code or not name or not level:
                continue
            field = f"{level}_code"
            candidate = PlaceMatch(
                field=field,
                code=code,
                name=name,
                score=_place_match_score(name, gram, level),
            )
            previous = found.get(code)
            if previous is None or previous.score < candidate.score:
                found[code] = candidate

    return tuple(sorted(found.values(), key=lambda item: -item.score)[:MAX_PLACE_CANDIDATES])


def did_you_mean(session: Session, parsed: ParsedQuery) -> str | None:
    """Suggest a corrected query when a term is not in the public vocabulary.

    Only tokens absent from the vocabulary are candidates: a correctly spelled
    word is never "corrected" into a different one. Suggestions are built from
    public data only, and are displayed, never applied automatically.
    """

    if not search_terms_available(session) or not parsed.terms:
        return None
    known: set[str] = set()
    for term in parsed.terms:
        if session.execute(
            text(f"SELECT 1 FROM {MV_NAME} WHERE token = :term LIMIT 1"), {"term": term}
        ).first():
            known.add(term)
    corrections: dict[str, str] = {}
    for term in parsed.terms:
        if len(term) < 4 or term in known:
            continue
        row = session.execute(
            text(
                f"SELECT token, similarity(token, :term) AS score FROM {MV_NAME} "
                "WHERE token % :term ORDER BY score DESC, token LIMIT 1"
            ),
            {"term": term},
        ).first()
        if row and float(row.score) >= MIN_SUGGESTION_SIMILARITY:
            corrections[term] = row.token
    if not corrections:
        return None
    words = [corrections.get(token, token) for token in parsed.tokens]
    suggestion = re.sub(r"\s+", " ", " ".join(words)).strip()
    if not suggestion or suggestion == normalize_query(parsed.raw):
        return None
    return suggestion
