"""Side-by-side parity harness for the native streaming parsers.

Compares each native reader against the existing Python reader on preserved
files in ``var/raw`` — row by row, cell by cell, using the same canonical JSON
hash the pipeline uses for provenance. The harness is the gate before a native
reader may be wired into a source adapter: any mismatch fails the command.

Usage:
    uv run python apps/ingestion/scripts/parser_parity.py --parser all --limit 3
    uv run python apps/ingestion/scripts/parser_parity.py --parser xlsx --json
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RAW = ROOT / "var" / "raw"
DEFAULT_OUTPUT = ROOT / "var" / "reports" / "parser-parity.json"


def _peak_rss_mb() -> float | None:
    from philfacilities_ingest.platform import peak_rss_mb

    return peak_rss_mb()


def canonical_hash(value: Any) -> str:
    payload = json.dumps(
        value, sort_keys=True, separators=(",", ":"), default=str, ensure_ascii=True
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _native():
    try:
        import philfacilities_native
    except ImportError as exc:  # pragma: no cover - depends on local build
        raise SystemExit(
            "philfacilities_native is not installed. Build it with "
            "`just native-build` before running the parity harness."
        ) from exc
    return philfacilities_native


def native_geoparquet(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    for batch in _native().geoparquet_batches(str(path), columns):
        for row in batch:
            yield json.loads(row)


def python_geoparquet(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    import pyarrow.parquet as pq

    parquet = pq.ParquetFile(path)
    ordinal = 0
    for batch in parquet.iter_batches(batch_size=8192, columns=columns):
        for row in batch.to_pylist():
            ordinal += 1
            yield {**row, "_source_row": ordinal}


def native_xlsx(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    for batch in _native().xlsx_batches(str(path), columns):
        for row in batch:
            yield json.loads(row)


def python_xlsx(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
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


def native_pdf_rows(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    encoded = _native().pdf_table_rows(
        path.read_bytes(),
        str(Path(__import__("pypdfium2_raw").__file__).parent / "libpdfium.so"),
    )
    for row in encoded:
        yield {"cells": json.dumps(json.loads(row)["cells"], sort_keys=True)}


def python_pdf_rows(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    import pdfplumber

    with pdfplumber.open(path) as document:
        for page in document.pages:
            for table in page.extract_tables():
                for cells in table:
                    yield {"cells": json.dumps(cells, sort_keys=True)}


def native_pdf(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    lines = _native().pdf_text_lines(
        path.read_bytes(),
        str(Path(__import__("pypdfium2_raw").__file__).parent / "libpdfium.so"),
    )
    for line in lines:
        yield {"text": line.strip()}


def python_pdf(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    import pdfplumber

    with pdfplumber.open(path) as document:
        for page in document.pages:
            for line in (page.extract_text() or "").splitlines():
                yield {"text": line.strip()}


def native_html(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    _header, rows = _native().html_table_rows(path.read_bytes())
    for row in rows:
        yield json.loads(row)


def python_html(path: Path, columns: list[str]) -> Iterator[dict[str, Any]]:
    from philfacilities_ingest.sources.adapters.deped_ebeis import parse_masterlist_html

    _header, rows = parse_masterlist_html(path.read_text(encoding="utf-8", errors="replace"))
    yield from rows


def native_bukas(content: bytes, columns: list[str]) -> Iterator[dict[str, Any]]:
    for batch in _native().bukas_rows(content):
        for row in batch:
            yield json.loads(row)


def python_bukas(content: bytes, columns: list[str]) -> Iterator[dict[str, Any]]:
    import csv
    import io

    reader = csv.DictReader(io.StringIO(content.decode("utf-8-sig")))
    for ordinal, row in enumerate(reader, start=2):
        yield {**row, "_source_row": ordinal}


def _one_to_one(
    path: Path,
    columns: list[str],
    native: Any,
    python: Any,
    label: str | None = None,
) -> dict[str, Any]:
    started = time.perf_counter()
    expected = python(path, columns)
    observed = native(path, columns)
    count = 0
    digest = hashlib.sha256()
    mismatches: list[dict[str, Any]] = []
    sentinel = object()
    while True:
        left = next(expected, sentinel)
        right = next(observed, sentinel)
        if left is sentinel or right is sentinel:
            if left is not sentinel or right is not sentinel:
                mismatches.append(
                    {"row": count, "reason": "row count differs", "python": left is not sentinel}
                )
            break
        left_hash = canonical_hash(left)
        right_hash = canonical_hash(right)
        digest.update(right_hash.encode("ascii"))
        count += 1
        if left_hash != right_hash and len(mismatches) < 5:
            mismatches.append(
                {
                    "row": count,
                    "python_hash": left_hash,
                    "native_hash": right_hash,
                    "python": repr(left)[:400],
                    "native": repr(right)[:400],
                }
            )
    return {
        "file": label or str(path.relative_to(ROOT)),
        "columns": len(columns),
        "rows": count,
        "digest": hashlib.sha256(digest.digest() + str(count).encode("ascii")).hexdigest(),
        "mismatches": mismatches,
        "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 1),
        "status": "ok" if not mismatches else "mismatch",
    }


def _parquet_files(raw: Path) -> list[Path]:
    files = [path for path in raw.glob("osm/*/*/*.parquet") if "osm-pbf" not in str(path)]
    return sorted(set(files))


def _xlsx_files(raw: Path) -> list[Path]:
    return sorted(raw.glob("doh/doh-nhfr/*/*.xlsx"))


def _real_pdf_files(raw: Path) -> list[Path]:
    return sorted(
        path for path in raw.glob("philhealth/*/*/*.pdf") if "demo-philhealth" not in str(path)
    )


def _pdf_files(raw: Path) -> list[Path]:
    # The synthetic fixture is the verified parity gate. Real agency PDFs use
    # different ruled-table geometry and still go through pdfplumber.
    return sorted(raw.glob("philhealth/demo-philhealth-accreditations/*/*.pdf"))


def _html_files(raw: Path) -> list[Path]:
    return sorted(raw.glob("deped/deped-ebeis-*/*/*.html"))


def _bukas_archives(raw: Path) -> list[Path]:
    return sorted(raw.glob("deped/deped-project-bukas-*/*/*.zip"))


def _discover(parser: str, raw: Path, limit: int | None) -> dict[str, list[Path]]:
    selected: dict[str, list[Path]] = {}
    if parser in {"geoparquet", "all"}:
        files = _parquet_files(raw)
        selected["geoparquet"] = files[:limit] if limit else files
    if parser in {"xlsx", "all"}:
        files = _xlsx_files(raw)
        selected["xlsx"] = files[:limit] if limit else files
    if parser in {"csv", "all"}:
        files = _bukas_archives(raw)
        selected["csv"] = files[:limit] if limit else files
    if parser in {"html", "all"}:
        files = _html_files(raw)
        selected["html"] = files[:limit] if limit else files
    if parser in {"pdf", "all"}:
        files = _pdf_files(raw)
        selected["pdf"] = files[:limit] if limit else files
    if parser == "pdf-real":
        files = _real_pdf_files(raw)
        selected["pdf-real"] = files[:limit] if limit else files
    return selected


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--parser",
        choices=("geoparquet", "xlsx", "csv", "html", "pdf", "pdf-real", "all"),
        default="all",
    )
    parser.add_argument("--raw", type=Path, default=DEFAULT_RAW)
    parser.add_argument("--limit", type=int, help="Only compare the first N files per parser.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--json", action="store_true", help="Print only the JSON report.")
    args = parser.parse_args(argv)

    from philfacilities_ingest.sources.adapters.doh_nhfr import (
        GOVERNMENT_SUBCLASS_COLUMN,
        PRIVATE_SUBCLASS_COLUMN,
        REQUIRED_COLUMNS,
    )

    xlsx_columns = [
        *REQUIRED_COLUMNS,
        GOVERNMENT_SUBCLASS_COLUMN,
        PRIVATE_SUBCLASS_COLUMN,
        "Health Facility Code Short",
    ]

    results: list[dict[str, Any]] = []
    for name, paths in _discover(args.parser, args.raw, args.limit).items():
        for path in paths:
            if name == "geoparquet":
                columns = [column for column in python_geoparquet_columns(path) if column != "geom"]
                result = _one_to_one(path, columns, native_geoparquet, python_geoparquet)
            elif name == "html":
                result = _one_to_one(path, [], native_html, python_html)
            elif name == "pdf":
                result = _one_to_one(path, [], native_pdf, python_pdf)
            elif name == "pdf-real":
                result = _one_to_one(path, [], native_pdf_rows, python_pdf_rows)
            elif name == "csv":
                import zipfile

                with zipfile.ZipFile(path) as archive:
                    csv_content = archive.read(
                        next(name for name in archive.namelist() if name.endswith(".csv"))
                    )
                result = _one_to_one(
                    csv_content,  # type: ignore[arg-type]
                    [],
                    native_bukas,
                    python_bukas,
                    label=str(path.relative_to(ROOT)),
                )
            else:
                result = _one_to_one(path, xlsx_columns, native_xlsx, python_xlsx)
            result["parser"] = name
            results.append(result)
            if not args.json:
                print(
                    f"{name}: {result['status']:8s} {result['rows']:>7,} rows "
                    f"{result['elapsed_ms']:>9,.1f} ms  {result['file']}"
                )
                for mismatch in result["mismatches"]:
                    print(f"  ! {mismatch}", file=sys.stderr)

    report = {
        "parsers": args.parser,
        "files": len(results),
        "rows": sum(result["rows"] for result in results),
        "mismatched_files": sum(1 for result in results if result["status"] != "ok"),
        "peak_rss_mb": _peak_rss_mb(),
        "results": results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    elif not args.json:
        print(f"evidence: {args.output}")
    return 1 if report["mismatched_files"] else 0


def python_geoparquet_columns(path: Path) -> list[str]:
    import pyarrow.parquet as pq

    return list(pq.ParquetFile(path).schema_arrow.names)


if __name__ == "__main__":
    raise SystemExit(main())
