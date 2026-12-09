"""Optional native encoders with a verified pure-Python fallback.

The Rust extension (``philfacilities_native``, built with maturin) supplies the
CPU-bound canonical/hash/COPY encoders for the bulk path. Every caller can run
without it: ``HAS_NATIVE`` is ``False`` and the identical Python implementations
below preserve existing hashes and PostgreSQL binary frames exactly.

The extension is deliberately a performance detail, not an adapter contract:
``SourceAdapter.parse/validate/normalize`` stay in Python and are unchanged.
"""

from __future__ import annotations

import hashlib
import json
import struct
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

try:  # pragma: no cover - depends on whether maturin built the extension
    import philfacilities_native as _native

    HAS_NATIVE = True
except ImportError:  # pragma: no cover - the normal pure-Python environment
    _native = None
    HAS_NATIVE = False

PG_COPY_HEADER = b"PGCOPY\n\xff\r\n\0" + b"\x00" * 8
PG_TRUNCATOR = b"\xff\xff"


def _native_safe(value: Any) -> bool:
    """True when Rust serialization is byte-identical to Python's json.dumps.

    Rust's float formatter (ryu) can differ from Python's repr (``1e-7`` vs
    ``1e-07``), and ``default=str`` values have no JSON equivalent. Raw payloads
    with either stay on the Python path so existing hashes never change.
    """

    if isinstance(value, float):
        return False
    if isinstance(value, dict):
        return all(isinstance(key, str) and _native_safe(item) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return all(_native_safe(item) for item in value)
    return isinstance(value, (str, int, bool, type(None)))


def canonical_json_bytes(value: Any) -> bytes:
    """Python's existing canonical JSON contract (also used for raw hashes)."""

    if HAS_NATIVE and _native_safe(value):
        # The Rust path accepts JSON values; scalars with default=str stay here.
        try:
            return _native.canonical_json(json.dumps(value, default=str)).encode("utf-8")
        except (TypeError, ValueError):  # pragma: no cover - defensive
            pass
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=True
    ).encode("utf-8")


def canonical_hash(value: Any) -> str:
    """SHA-256 of the canonical JSON bytes, lowercase hex."""

    if HAS_NATIVE and _native_safe(value):
        try:
            return _native.canonical_hash(json.dumps(value, default=str))
        except (TypeError, ValueError):  # pragma: no cover - defensive
            pass
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def jsonb_bytes(value: Any) -> bytes:
    """PostgreSQL jsonb v1 binary payload: version byte plus JSON text."""

    if HAS_NATIVE and _native_safe(value):
        try:
            return bytes(_native.jsonb_bytes(json.dumps(value, default=str)))
        except (TypeError, ValueError):  # pragma: no cover - defensive
            pass
    return b"\x01" + canonical_json_bytes(value)


def pg_copy_header() -> bytes:
    return bytes(_native.pg_copy_header()) if HAS_NATIVE else PG_COPY_HEADER


def pg_truncator() -> bytes:
    return bytes(_native.pg_truncator()) if HAS_NATIVE else PG_TRUNCATOR


def pg_copy_row(fields: list[bytes | None]) -> bytes:
    """Build one binary COPY row from already-encoded PostgreSQL field bytes."""

    if HAS_NATIVE:
        return bytes(_native.pg_copy_row(fields))
    row = bytearray(struct.pack("!h", len(fields)))
    for field in fields:
        if field is None:
            row.extend(struct.pack("!i", -1))
        else:
            row.extend(struct.pack("!i", len(field)))
            row.extend(field)
    return bytes(row)


def encode_text(value: str) -> bytes:
    return value.encode("utf-8")


def encode_uuid(value: uuid.UUID | bytes) -> bytes:
    return value.bytes if isinstance(value, uuid.UUID) else bytes(value)


def encode_int4(value: int) -> bytes:
    return struct.pack("!i", value)


def encode_int8(value: int) -> bytes:
    return struct.pack("!q", value)


def encode_float8(value: float) -> bytes:
    return struct.pack("!d", value)


def encode_bool(value: bool) -> bytes:
    return b"\x01" if value else b"\x00"


def ewkb_point(longitude: float, latitude: float, srid: int = 4326) -> bytes:
    """Little-endian PostGIS EWKB POINT (type 1 | SRID flag, srid, lon, lat)."""

    if HAS_NATIVE and srid == 4326:
        return bytes(_native.ewkb_point(longitude, latitude))
    return b"\x01" + struct.pack("<IIdd", 0x20000001, srid, longitude, latitude)


def uuid7() -> uuid.UUID:
    """Monotonic RFC 9562 UUIDv7; native when available, Python otherwise."""

    if HAS_NATIVE:
        return uuid.UUID(_native.uuid7())
    from philfacilities_core.domain.uuid7 import uuid7 as python_uuid7

    return python_uuid7()


def geoparquet_columns(path: Path | str) -> list[str]:
    """Column names in file order, including the pruning candidate ``geom``."""

    if HAS_NATIVE:
        return list(_native.geoparquet_columns(str(path)))
    import pyarrow.parquet as pq

    return list(pq.ParquetFile(path).schema_arrow.names)


def iter_geoparquet_rows(
    path: Path | str,
    columns: list[str],
    *,
    batch_size: int = 8192,
) -> Iterator[dict[str, Any]]:
    """Stream selected GeoParquet columns, never materialising ``geom``."""

    if HAS_NATIVE:
        # Batched crossings keep the per-row Python overhead off the hot path.
        for batch in _native.geoparquet_batches(str(path), list(columns), batch_size):
            for row in batch:
                yield json.loads(row)
        return
    import pyarrow.parquet as pq

    ordinal = 0
    for batch in pq.ParquetFile(path).iter_batches(batch_size=batch_size, columns=columns):
        for row in batch.to_pylist():
            ordinal += 1
            yield {**row, "_source_row": ordinal}


def pdf_text_lines(content: bytes) -> list[str]:
    """Extract visible PDF text lines with the bundled PDFium library."""

    if not HAS_NATIVE:
        raise RuntimeError("No native PDF reader; use the pdfplumber path.")
    import pypdfium2_raw

    library = Path(pypdfium2_raw.__file__).parent / "libpdfium.so"
    return list(_native.pdf_text_lines(content, str(library)))


def parse_html_table(content: bytes | str) -> tuple[list[str], list[dict[str, Any]]]:
    """Parse the first HTML table into cleaned headers and row mappings."""

    if HAS_NATIVE:
        payload = content.encode("utf-8") if isinstance(content, str) else content
        header, rows = _native.html_table_rows(payload)
        return list(header), [json.loads(row) for row in rows]
    raise RuntimeError("No native HTML reader; callers must use the Python parser.")


def iter_bukas_rows(content: bytes) -> Iterator[dict[str, Any]]:
    """Stream raw Project Bukas CSV rows with their `_source_row` ordinal."""

    if HAS_NATIVE:
        for batch in _native.bukas_rows(content):
            for row in batch:
                yield json.loads(row)
        return
    import csv
    import io

    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    for ordinal, row in enumerate(reader, start=2):
        yield {**row, "_source_row": ordinal}


def iter_xlsx_rows(path: Path | str, columns: list[str]) -> Iterator[dict[str, Any]]:
    """Stream raw cell values for the requested XLSX columns."""

    if HAS_NATIVE:
        for batch in _native.xlsx_batches(str(path), list(columns)):
            for row in batch:
                yield json.loads(row)
        return
    import openpyxl

    workbook = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        rows = workbook[workbook.sheetnames[0]].iter_rows(values_only=True)
        header = next(rows)
        names = [str(value).strip() if value is not None else "" for value in header]
        indices = [names.index(column) for column in columns]
        for row_number, row in enumerate(rows, start=2):
            if row is None or all(value in (None, "") for value in row):
                continue
            yield {
                **{
                    column: row[index] if index < len(row) else None
                    for column, index in zip(columns, indices, strict=True)
                },
                "_xlsx_row": row_number,
            }
    finally:
        workbook.close()
