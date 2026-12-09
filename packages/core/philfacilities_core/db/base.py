from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from geoalchemy2 import Geography, Geometry
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    desc,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from ..domain.uuid7 import uuid7

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def uuid7_pk() -> Mapped[uuid.UUID]:
    """Ordered primary key for high-volume, append-heavy tables.

    The default is applied client-side so ORM inserts and set-based SQL inserts
    both receive ordered keys; migration 0036 installs the equivalent server-side
    default for inserts that omit the column entirely.
    """

    # The matching server-side default is installed by migration 0036 so that
    # set-based INSERT ... SELECT statements also get ordered keys. It is not
    # declared here: migration 0001 runs create_all before 0036 defines the
    # function, so a metadata-level DEFAULT would break a fresh database.
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid7)


def created_at() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


def _default_inclusion_class(context) -> str:
    """Keep direct ORM construction safe for legacy/tests.

    Ingested records pass an explicit class. A caller that only sets ownership
    still gets the conservative mapping; unknown ownership never becomes a
    public government facility by accident.
    """

    ownership = (context.get_current_parameters().get("ownership") or "").strip().lower()
    if ownership == "government":
        return "GOVERNMENT_FACILITY"
    if ownership == "private":
        return "PRIVATE_PUBLIC_SERVICE_PROVIDER"
    return "DISCOVERY_CANDIDATE"


__all__ = [
    "JSONB",
    "NAMING_CONVENTION",
    "UUID",
    "Any",
    "Base",
    "BigInteger",
    "Boolean",
    "CheckConstraint",
    "Date",
    "DateTime",
    "Decimal",
    "DeclarativeBase",
    "Float",
    "ForeignKey",
    "Geography",
    "Geometry",
    "Index",
    "Integer",
    "Mapped",
    "MetaData",
    "Numeric",
    "String",
    "Text",
    "UniqueConstraint",
    "_default_inclusion_class",
    "annotations",
    "created_at",
    "date",
    "datetime",
    "desc",
    "func",
    "mapped_column",
    "text",
    "uuid",
    "uuid7",
    "uuid7_pk",
    "uuid_pk",
]
