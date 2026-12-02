"""Shared binary-COPY TEMP-table writer for set-based pipeline stages.

Rows are staged as text fields and cast in SQL, which avoids PostgreSQL's
binary representations for numeric/date/uuid while still using the fast binary
COPY protocol. Callers keep their existing Python-side precedence logic; this
module only replaces per-row ORM inserts with one staged statement.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

import philfacilities_ingest.native as native


def stage_rows(
    session: Session,
    *,
    temp_table: str,
    columns: Sequence[str],
    rows: Iterable[dict[str, Any]],
    json_columns: frozenset[str] = frozenset(),
) -> int:
    """COPY mapping rows into a session temp table. Returns the row count."""

    materialized = list(rows)
    if not materialized:
        return 0
    connection = session.connection()
    connection.execute(text(f"DROP TABLE IF EXISTS pg_temp.{temp_table}"))
    connection.execute(
        text(
            f"CREATE TEMP TABLE {temp_table} ("
            + ", ".join(f"{column} text" for column in columns)
            + ") ON COMMIT DROP"
        )
    )
    cursor = connection.connection.dbapi_connection.cursor()
    try:
        with cursor.copy(
            f"COPY {temp_table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT binary)"
        ) as writer:
            writer.write(native.pg_copy_header())
            for row in materialized:
                fields: list[bytes | None] = []
                for column in columns:
                    value = row.get(column)
                    if value is None:
                        fields.append(None)
                    elif column in json_columns:
                        fields.append(
                            native.encode_text(json.dumps(value, default=str, sort_keys=True))
                        )
                    else:
                        fields.append(native.encode_text(str(value)))
                writer.write(native.pg_copy_row(fields))
            writer.write(native.pg_truncator())
    finally:
        cursor.close()
    return len(materialized)
