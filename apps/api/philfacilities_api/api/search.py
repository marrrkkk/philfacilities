"""Typeahead suggestions for the directory search box.

Read-only. Every branch applies the same publication gate as the facility list,
and the did-you-mean vocabulary is itself built from public records only.
"""

from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from philfacilities_core.db.models import Facility
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import SearchSuggestion, SearchSuggestResponse
from ..services import (
    did_you_mean,
    facility_search_scores,
    facility_trigram_threshold,
    lookup_places,
    parse_query,
    place_level_label,
    public_facility_index_filter,
    suggest_facilities_by_name,
)
from ..services.search_query import normalize_place_name, tokenize

router = APIRouter(prefix="/search", tags=["facilities"])


@router.get(
    "/suggest", response_model=SearchSuggestResponse, summary="Autocomplete facilities and places"
)
def suggest(
    db: Annotated[Session, Depends(get_db)],
    q: str = Query("", max_length=200),
    limit: int = Query(6, ge=1, le=10),
) -> SearchSuggestResponse:
    # Typeahead matches the literal words the user typed; it must not drop a
    # category word just because the directory would turn it into a filter.
    parsed = parse_query(q, strip_intent=False)
    if not parsed.tokens:
        return SearchSuggestResponse(query=q)

    def as_suggestions(rows) -> list[SearchSuggestion]:
        seen: set[str] = set()
        result: list[SearchSuggestion] = []
        for facility_id, slug, name, facility_type, score in rows:
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            result.append(
                SearchSuggestion(
                    type="facility",
                    id=slug or str(facility_id),
                    label=name,
                    secondary=facility_type,
                    score=float(score) if score is not None else None,
                )
            )
        return result

    suggestions: list[SearchSuggestion] = []
    # Name-first: the indexed substring lookup (then trigram typo fallback) is
    # far cheaper than the scored six-branch plan. The full plan remains as a
    # fallback so source-record/address matches are not lost for these queries.
    with facility_trigram_threshold(db):
        name_rows = suggest_facilities_by_name(db, parsed, max(1, limit // 2))
        if name_rows:
            suggestions.extend(as_suggestions(name_rows))
        else:
            plan = facility_search_scores(q, session=db)
            if plan.scores is not None:
                rows = db.execute(
                    select(
                        Facility.id,
                        Facility.slug,
                        Facility.display_name,
                        Facility.facility_type,
                        plan.scores.c.score,
                    )
                    .outerjoin(plan.scores, plan.scores.c.facility_id == Facility.id)
                    .where(
                        *public_facility_index_filter(),
                        plan.scores.c.facility_id.is_not(None),
                    )
                    .order_by(plan.scores.c.score.desc(), Facility.display_name.asc())
                    .limit(max(1, limit // 2))  # leave room for place suggestions
                ).all()
                suggestions.extend(as_suggestions(rows))

    if len(suggestions) < limit:
        seen_places: set[str] = set()
        query_tokens = set(parsed.tokens)
        for place in lookup_places(db, parsed):
            # Suggestions must be precise: the fuzzy candidates that help a
            # full search page ("Manilan" for "manila") are noise in a
            # dropdown. Require every word of the place name to be one the
            # user actually typed.
            place_name = re.sub(r"\([^)]*\)", "", normalize_place_name(place.name))
            name_tokens = tokenize(place_name)[0]
            if not name_tokens or any(token not in query_tokens for token in name_tokens):
                continue
            # Several municipalities can share a name ("San Jose"), and a
            # barangay often repeats its city ("Manila"). One row per place
            # name keeps the dropdown useful without extra API work.
            place_key = normalize_place_name(place.name)
            if place_key in seen_places:
                continue
            seen_places.add(place_key)
            suggestions.append(
                SearchSuggestion(
                    type="place",
                    id=place.code,
                    label=place.name,
                    secondary=place_level_label(place.field),
                    score=place.score,
                )
            )
            if len(suggestions) >= limit:
                break

    return SearchSuggestResponse(
        query=q,
        suggestions=suggestions,
        did_you_mean=did_you_mean(db, parsed),
    )
