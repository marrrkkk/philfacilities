"""Service helpers: search.

Split from ``services.py``; the package __init__ re-exports every name.

The public condition keeps the legacy branch structure used by map, nearby,
download and domain endpoints. ``facility_search_scores`` adds relevance scores
for the opt-in ``sort=relevance`` list path: exact and phrase matches first,
then weighted full-text matches, then trigram fallbacks, then source/address/
locality matches. All branches are uncorrelated ID queries so PostgreSQL can
use the GIN indexes once per branch, as the original substring query did.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal

from philfacilities_core.db.models import (
    AdministrativeUnit,
    Facility,
    FacilityLocation,
    FacilitySourceLink,
    SourceRecord,
)
from sqlalchemy import (
    Float,
    and_,
    case,
    cast,
    func,
    literal,
    literal_column,
    or_,
    select,
    union_all,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Session
from sqlalchemy.sql import Select

from .loaders import latest_geographic_release_id
from .search_query import (
    SEARCH_CONFIG,
    ParsedQuery,
    normalize_query,
    parse_query,
    tokens_covered,
)


def decimal_to_float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None


def utcnow() -> datetime:
    return datetime.now(UTC)


def _as_score(expression) -> object:
    """Keep every branch's score in the same numeric type for UNION ALL."""

    return cast(expression, Float)


def _fts_score(vector, tsquery, base: float, multiplier: float):
    # ts_rank_cd's flag 2 divides by document length; flag 32 would only scale.
    return _as_score(literal(base) + literal(multiplier) * func.ts_rank_cd(vector, tsquery, 2))


TRIGRAM_THRESHOLD = 0.55


def _trigram(expression, query: str):
    # Full-string similarity, not word_similarity: the latter let "school 01"
    # match every school in the demo set because one shared word was enough.
    return func.similarity(expression, query)


def _trigram_condition(expression, query: str, threshold: float = TRIGRAM_THRESHOLD):
    # The % operator is the GIN-indexable form; the explicit threshold tightens
    # its default 0.3 without turning the branch into a sequential scan.
    return and_(expression.op("%")(query), _trigram(expression, query) >= threshold)


def _trigram_score(expression, query: str, base: float, multiplier: float):
    return _as_score(literal(base) + literal(multiplier) * _trigram(expression, query))


def _exact_phrase_tsquery(parsed: ParsedQuery) -> str:
    """Adjacent-lexeme query for exact names; stays GIN-indexable.

    The earlier exact branch compared ``regexp_replace(lower(translate(name)))``
    to a literal, which forced a sequential scan of the national dataset.
    """

    words = parsed.phrases[0] if parsed.phrases else tuple(parsed.match_tokens)
    parts: list[str] = []
    for word in words:
        escaped = word.replace("'", "''")
        parts.append(f"('{escaped}' | '-{escaped}')" if word.isdigit() else f"'{escaped}'")
    return " <-> ".join(parts)


def _tokens_match(name: str, tokens: tuple[str, ...]) -> bool:
    """Require every query token to have a close token in a candidate place name.

    Trigram similarity alone treated ``Synthetic City A1-1`` and
    ``Synthetic City A2-1`` as the same place. This guard keeps the fuzzy
    locality branch but rejects candidates whose distinctive tokens differ.
    """

    name_tokens = tuple(re.findall(r"[^\W_]+", normalize_query(name)))
    return tokens_covered(tokens, name_tokens)


def _locality_prefixes(
    session: Session, parsed: ParsedQuery, query_text: str
) -> list[tuple[str, str]]:
    """Return (level, code) prefixes of current places matching every token."""

    latest_release = latest_geographic_release_id()
    rows = session.execute(
        select(
            AdministrativeUnit.psgc_code,
            AdministrativeUnit.geographic_level,
            AdministrativeUnit.name,
        )
        .where(
            AdministrativeUnit.release_id == latest_release,
            _trigram_condition(AdministrativeUnit.name, query_text, 0.35),
        )
        .order_by(_trigram(AdministrativeUnit.name, query_text).desc())
        .limit(50)
    ).all()
    accepted: list[tuple[str, str]] = []
    for code, level, name in rows:
        if code and level and _tokens_match(name, parsed.tokens):
            accepted.append((level, code))
    return accepted


def _branches(parsed: ParsedQuery, session: Session | None = None) -> list[Select]:
    """One ranked ID query per evidence branch; caller UNION ALLs them."""

    query_text = " ".join(parsed.match_tokens)
    tsquery = func.to_tsquery(SEARCH_CONFIG, parsed.tsquery)
    branches: list[Select] = []

    if parsed.intent_only:
        # Intent alone (e.g. "hospital in Manilla") is a filter, not a text
        # query. The outer publication and intent filters do the narrowing.
        branches.append(
            select(
                Facility.id.label("facility_id"),
                _as_score(literal(0.5)).label("score"),
            )
        )

    # Exact adjacent-lexeme name (indexed through the generated tsvector).
    exact_expression = _exact_phrase_tsquery(parsed)
    facilities_vector = literal_column("core.facilities.search_vector", TSVECTOR)
    if exact_expression:
        exact = func.to_tsquery(SEARCH_CONFIG, exact_expression)
        branches.append(
            select(
                Facility.id.label("facility_id"),
                _as_score(literal(1.0)).label("score"),
            ).where(facilities_vector.op("@@")(exact))
        )

    # Quoted phrase, or the whole query when no phrase was quoted.
    phrases = [" ".join(phrase) for phrase in parsed.phrases]
    if not phrases and len(parsed.match_tokens) > 1:
        phrases = [" ".join(parsed.match_tokens)]
    if phrases:
        branches.append(
            select(
                Facility.id.label("facility_id"),
                _as_score(literal(0.85)).label("score"),
            ).where(
                or_(
                    *[Facility.display_name.ilike(f"%{phrase}%") for phrase in phrases],
                    *[Facility.official_name.ilike(f"%{phrase}%") for phrase in phrases],
                )
            )
        )

    if parsed.tsquery:
        branches.append(
            select(
                Facility.id.label("facility_id"),
                _fts_score(facilities_vector, tsquery, 0.5, 0.3).label("score"),
            ).where(facilities_vector.op("@@")(tsquery))
        )

    if query_text:
        name_similarity = _trigram_condition(Facility.display_name, query_text)
        branches.append(
            select(
                Facility.id.label("facility_id"),
                _trigram_score(Facility.display_name, query_text, 0.25, 0.3).label("score"),
            ).where(name_similarity)
        )

    latest_release = latest_geographic_release_id()

    if parsed.tsquery:
        source_vector = literal_column("source.records.search_vector", TSVECTOR)
        branches.append(
            select(
                FacilitySourceLink.facility_id.label("facility_id"),
                _fts_score(source_vector, tsquery, 0.42, 0.2).label("score"),
            )
            .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
            .where(source_vector.op("@@")(tsquery))
        )
    # Source identifiers are identity, not prose: never treat two similar IDs
    # as the same record. FTS prefix matching above is their only fuzzy-ish path.

    if parsed.tsquery:
        address_vector = literal_column("core.facility_locations.search_vector", TSVECTOR)
        branches.append(
            select(
                FacilityLocation.facility_id.label("facility_id"),
                _fts_score(address_vector, tsquery, 0.35, 0.2).label("score"),
            ).where(
                FacilityLocation.is_current.is_(True),
                address_vector.op("@@")(tsquery),
            )
        )
    if query_text:
        branches.append(
            select(
                FacilityLocation.facility_id.label("facility_id"),
                _trigram_score(FacilityLocation.address_text, query_text, 0.2, 0.2).label("score"),
            ).where(
                FacilityLocation.is_current.is_(True),
                _trigram_condition(FacilityLocation.address_text, query_text),
            )
        )

    # A location stores only its own PSGC code. Truncate a matching unit's code
    # to its level prefix (region 2, province 5, municipality 7, barangay 10) so
    # a municipality/province/region name finds the facilities below it while a
    # province name does not pull in a whole municipality. The current geographic
    # release is used so retired names do not resurface.
    if query_text and session is not None:
        # Resolve candidate places first in Python (indexed trigram lookup).
        # Joining administrative_units inside the scored UNION made PostgreSQL
        # scan every current location when the query contained no place name.
        prefixes: list[str] = []
        for level, code in _locality_prefixes(session, parsed, query_text):
            if level == "region":
                prefixes.append(code[:2])
            elif level == "province":
                prefixes.append(code[:5])
            elif level == "municipality":
                prefixes.append(code[:7])
            else:
                prefixes.append(code)
        if prefixes:
            branches.append(
                select(
                    FacilityLocation.facility_id.label("facility_id"),
                    _as_score(literal(0.35)).label("score"),
                ).where(
                    FacilityLocation.is_current.is_(True),
                    or_(*[func.starts_with(FacilityLocation.psgc_code, p) for p in prefixes]),
                )
            )
    elif parsed.tsquery:
        # Legacy path (map/nearby/downloads) has no DB session to pre-resolve
        # places; keep the SQL join there.
        matched_prefix = case(
            (
                AdministrativeUnit.geographic_level == "region",
                func.substr(AdministrativeUnit.psgc_code, 1, 2),
            ),
            (
                AdministrativeUnit.geographic_level == "province",
                func.substr(AdministrativeUnit.psgc_code, 1, 5),
            ),
            (
                AdministrativeUnit.geographic_level == "municipality",
                func.substr(AdministrativeUnit.psgc_code, 1, 7),
            ),
            else_=AdministrativeUnit.psgc_code,
        )
        locality_join = and_(
            AdministrativeUnit.release_id == latest_release,
            func.starts_with(FacilityLocation.psgc_code, matched_prefix),
        )
        admin_vector = literal_column("geo.administrative_units.search_vector", TSVECTOR)
        branches.append(
            select(
                FacilityLocation.facility_id.label("facility_id"),
                _fts_score(admin_vector, tsquery, 0.3, 0.15).label("score"),
            )
            .join(AdministrativeUnit, locality_join)
            .where(
                FacilityLocation.is_current.is_(True),
                admin_vector.op("@@")(tsquery),
            )
        )
    return branches


class SearchPlan:
    """A parsed query plus its merged, scored facility-ID set."""

    def __init__(self, parsed: ParsedQuery, session: Session | None = None) -> None:
        self.parsed = parsed
        branches = _branches(parsed, session)
        if branches:
            combined = union_all(*branches).subquery("search_branches")
            self.scores = (
                select(
                    combined.c.facility_id.label("facility_id"),
                    func.max(combined.c.score).label("score"),
                )
                .group_by(combined.c.facility_id)
                .subquery("search_scores")
            )
        else:
            self.scores = None

    @property
    def condition(self):
        if self.scores is None:
            return literal(False)
        return Facility.id.in_(select(self.scores.c.facility_id))


def facility_search_scores(
    q: str, *, parsed: ParsedQuery | None = None, session: Session | None = None
) -> SearchPlan:
    """Return the ranked score set and the parsed query for ``sort=relevance``."""

    return SearchPlan(parsed if parsed is not None else parse_query(q), session)


def facility_search_condition(q: str):
    """Return a condition matching facilities by name, source key, address, or locality.

    Kept for map, nearby, download and domain endpoints. The actual matching is
    the same ranked search used by the directory; only the ordering differs.
    """

    return SearchPlan(parse_query(q, strip_intent=False)).condition
