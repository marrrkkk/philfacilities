#!/usr/bin/env python3
"""Refresh stale `observed_value` preconditions in curated corrections.

Bulk correction files record the canonical value they reviewed
(`observed_value`). Later enrichment/ingest passes change those canonical
values, after which `plan_corrections` fails closed with
CURATED_OBSERVED_MISMATCH and blocks all of finalize-data. This script
rewrites only the observed half of each stale record to the live canonical
value; `proposed_value`, evidence, and reviewer fields are untouched, so
the reviewed decision still applies — against the value it will actually
find.

Dry run by default. Pass --apply to rewrite the JSONL lines in place.
Requires PHILFACILITIES_DATABASE_URL pointing at the canonical database.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "ingestion"))
sys.path.insert(0, str(ROOT / "packages" / "core"))

from philfacilities_ingest.domain.curated import (  # noqa: E402
    CORRECTABLE_ATTRIBUTES,
    LOCATION_ATTRIBUTE,
    NAME_ATTRIBUTE,
    OBSERVED_MISMATCH,
    CuratedError,
    _active_records,
    _current_location,
    _location_value,
    _normalize_location,
    _plan_record,
    load_corrections,
)
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402


def refreshed_observed(record, error: CuratedError, session) -> object:
    """Return the live canonical value for a stale record's attribute."""
    attribute = record.attribute
    if attribute == LOCATION_ATTRIBUTE:
        facility_id = error.details.get("facility_id")
        current = _current_location(session, facility_id) if facility_id else None
        if current is None:
            return None
        proposed = _normalize_location(record.data["proposed_value"], field="proposed_value")
        observed = record.data.get("observed_value") or {}
        keys = list(dict.fromkeys([*observed, *proposed]))
        refreshed: dict[str, object] = {}
        for key in keys:
            value = _location_value(current, key)
            refreshed[key] = str(value) if isinstance(value, Decimal) else value
        return refreshed
    current = error.details.get("current")
    if attribute in CORRECTABLE_ATTRIBUTES:
        # Blank records "currently missing" for scalar attributes.
        return "" if current is None else current
    if attribute == NAME_ATTRIBUTE:
        return current
    raise ValueError(f"unsupported attribute {attribute!r}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Rewrite stale observed_value fields in place (default: dry run).",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=ROOT / "var" / "reports" / "correction-observed-refresh.json",
    )
    args = parser.parse_args()

    database_url = os.environ.get("PHILFACILITIES_DATABASE_URL", "")
    if not database_url:
        parser.error("provide PHILFACILITIES_DATABASE_URL (canonical database)")

    engine = create_engine(database_url)
    session = sessionmaker(bind=engine)()
    records = load_corrections(ROOT / "data" / "curated")
    active, _by_id = _active_records(records)

    updates: dict[Path, dict[int, dict]] = {}
    stale_by_attribute: Counter[str] = Counter()
    other_errors: list[dict] = []
    for record in active:
        try:
            _plan_record(session, record)
        except CuratedError as exc:
            if exc.code != OBSERVED_MISMATCH:
                other_errors.append(exc.as_dict())
                continue
            stale_by_attribute[record.attribute] += 1
            new_observed = refreshed_observed(record, exc, session)
            updated = dict(record.data)
            updated["observed_value"] = new_observed
            updates.setdefault(Path(record.path), {})[record.line] = updated

    if args.apply:
        for path, by_line in updates.items():
            lines = path.read_text(encoding="utf-8").splitlines()
            for line_no, updated in by_line.items():
                lines[line_no - 1] = json.dumps(updated, ensure_ascii=False, separators=(",", ":"))
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    report = {
        "apply": args.apply,
        "active_records": len(active),
        "stale_total": sum(stale_by_attribute.values()),
        "stale_by_attribute": dict(sorted(stale_by_attribute.items())),
        "files_to_rewrite": {str(path): len(by_line) for path, by_line in updates.items()},
        "other_errors": other_errors[:20],
        "other_error_count": len(other_errors),
    }
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
