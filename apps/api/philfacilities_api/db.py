from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session, sessionmaker

from .config import get_settings

settings = get_settings()
engine = create_engine(settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


def tune_parallel_aggregate(db: Session) -> None:
    """Let PostgreSQL parallelise a national aggregate.

    The default cost model assumes a hash join is cheap per row and leaves
    these queries on one core, even though a full national pass is the most
    expensive request the API serves. The setting is transaction-local, so it
    never leaks to the next request on a pooled connection.
    """
    db.execute(text("SET LOCAL parallel_setup_cost = 0"))
    db.execute(text("SET LOCAL parallel_tuple_cost = 0.001"))
