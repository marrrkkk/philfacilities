"""Geography release and administrative-unit responses."""

from __future__ import annotations

from typing import Any

from ._base import (
    BaseModel,
    ORMModel,
    date,
    datetime,
    uuid,
)


class GeographyReleaseOut(ORMModel):
    id: uuid.UUID
    release_label: str
    reference_date: date | None = None
    published_at: datetime | None = None
    retrieved_at: datetime
    source_url: str | None = None
    is_synthetic: bool = False


class AdministrativeUnitOut(ORMModel):
    id: uuid.UUID
    release_id: uuid.UUID
    psgc_code: str
    name: str
    geographic_level: str
    parent_psgc_code: str | None = None
    correspondence_code: str | None = None
    urban_rural: str | None = None
    island_region: str | None = None
    valid_from: date | None = None
    valid_to: date | None = None


class GeographyCrosswalkOut(BaseModel):
    from_psgc_code: str
    to_psgc_code: str | None = None
    change_type: str
    from_release: str
    to_release: str
    evidence: dict[str, Any] | None = None


__all__ = [
    "AdministrativeUnitOut",
    "GeographyCrosswalkOut",
    "GeographyReleaseOut",
]
