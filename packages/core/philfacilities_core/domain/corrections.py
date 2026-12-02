"""Single source of truth for the correction-intake field allowlist.

Only canonical, source-backed, non-identity fields may be proposed. This mirrors
the safe allowlist used by field fusion; names, coordinates, inclusion class,
publication state, and operational/licence status are deliberately absent. The
ingest review commands import this same set so intake and application cannot
drift apart.
"""

from __future__ import annotations

CORRECTABLE_ATTRIBUTES: frozenset[str] = frozenset(
    {
        "facility_subtype",
        "ownership",
        "ownership_type",
        "operator_type",
        "record_status",
    }
)

ATTRIBUTE_HELP = (
    "One of: " + ", ".join(sorted(CORRECTABLE_ATTRIBUTES)) + ". Other fields cannot be proposed."
)
