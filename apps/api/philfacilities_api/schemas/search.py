"""Search intent, list and suggestion responses."""

from __future__ import annotations

from typing import Literal

from ._base import (
    BaseModel,
    Field,
)
from .facilities import (
    FacilitySummary,
)


class SearchIntentOut(BaseModel):
    """A detected filter shown as a removable chip in the directory."""

    field: str
    value: str
    label: str
    confidence: Literal["applied", "suggested"] = "applied"


class FacilityListResponse(BaseModel):
    items: list[FacilitySummary]
    next_cursor: str | None = None
    has_more: bool = False
    # ``total=false`` skips the count(*) for clients that only need pages.
    # The default path still returns an integer, so existing clients are unchanged.
    total: int | None = None
    limit: int
    # Relevance scores aligned with `items`; null on the default browse path.
    # Kept at the page level so detail and compact card shapes never change.
    scores: list[float | None] | None = None
    # Smart-search metadata. Empty/null on the default browse path so existing
    # clients keep the same effective payload.
    did_you_mean: str | None = None
    applied_intent: list[SearchIntentOut] = Field(default_factory=list)
    suggested_intent: list[SearchIntentOut] = Field(default_factory=list)
    sort: Literal["updated", "relevance"] = "updated"


class SearchSuggestion(BaseModel):
    type: Literal["facility", "place"]
    id: str
    label: str
    secondary: str | None = None
    score: float | None = None


class SearchSuggestResponse(BaseModel):
    query: str
    suggestions: list[SearchSuggestion] = Field(default_factory=list)
    did_you_mean: str | None = None


__all__ = [
    "FacilityListResponse",
    "SearchIntentOut",
    "SearchSuggestResponse",
    "SearchSuggestion",
]
