"""Shared primitives for the ingestion pipeline package.

``IngestResult``, engine helpers, and the small JSON/slug utilities are used by
every stage. Keeping them here prevents the stage modules from importing each
other for incidental helpers.
"""

from __future__ import annotations

import hashlib
import json
import re
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from philfacilities_ingest.config import (
    IngestSettings,
)
from philfacilities_ingest.pipeline.stats import (
    IngestStats,
)

# Flush pending canonical objects every N candidates. This is large enough that
# SQLAlchemy emits multi-row INSERT batches, and small enough that an 83k-row
# release does not hold every ORM object in memory at once.
APPLY_FLUSH_BATCH_SIZE = 2000


@dataclass
class IngestResult:
    dataset: str
    release_label: str
    release_id: str | None
    status: str
    report_json: str | None = None
    report_markdown: str | None = None
    stats: IngestStats = field(default_factory=IngestStats)
    issues: list[dict[str, Any]] = field(default_factory=list)


def build_engine(settings: IngestSettings):
    # Bound parameters can carry source payloads and personal data. Keep them
    # out of exception messages and logs; the statement and error code remain.
    engine = create_engine(
        settings.database_url,
        pool_pre_ping=True,
        future=True,
        hide_parameters=True,
    )

    @event.listens_for(engine, "connect")
    def _ingest_connection_settings(dbapi_connection, _connection_record) -> None:
        # LLVM JIT compilation costs more than it saves on one-shot bulk MERGE
        # and ANY plans. Set it on the connection so every statement in the
        # ingest session benefits, including the first one.
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("SET jit = off")
        finally:
            cursor.close()

    return engine


def configure_ingest_session(session: Session, settings: IngestSettings) -> None:
    """Bound durability and JIT for a release transaction.

    ``SET LOCAL`` keeps the settings scoped to this ingest transaction even when
    the caller owns the session (the CLI and integration fixtures do). Raw
    releases remain immutable on disk, so losing the last ~200 ms of WAL on a
    crash cannot corrupt canonical data.
    """

    sync = "on" if settings.synchronous_commit else "off"
    session.execute(text("SET LOCAL jit = off"))
    session.execute(text(f"SET LOCAL synchronous_commit = {sync}"))


def session_factory(engine):
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")[:120] or "record"


def _hash(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, default=str, separators=(",", ":")).encode()
    ).hexdigest()


def _json(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, uuid.UUID):
        return str(value)
    return value
