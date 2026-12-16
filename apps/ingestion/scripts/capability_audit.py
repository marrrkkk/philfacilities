"""Capability signal audit (ADR 0017 evidence).

Reads the newest preserved NHFR release under ``var/raw/doh`` and reports,
per candidate field, the non-null count, fill ratio, distinct values, and
whether any value encodes absence (e.g. "Not available"). This is an audit
tool, not part of the ingestion pipeline: it never writes canonical data.

Usage:
    uv run python apps/ingestion/scripts/capability_audit.py
    uv run python apps/ingestion/scripts/capability_audit.py --out var/reports/capability-audit.md
"""

from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

CANDIDATE_FIELDS = (
    "facility_type_detail",
    "facility_subtype",
    "service_capability",
    "licensing_status",
    "provider_category",
    "benefit_package",
    "accreditation_category",
)

# NHFR xlsx column name -> audit row key.
NHFR_COLUMNS = {
    "Health Facility Type": "facility_type_detail",
    "Service Capability": "service_capability",
    "Licensing Status": "licensing_status",
    "Facility Major Type": "facility_major_type",
}


def _clean(value: object) -> str:
    return str(value).strip() if value is not None else ""


def _encodes_absence(value: str) -> bool:
    lowered = value.strip().lower()
    return (
        lowered in {"none", "no", "n/a", "not applicable"}
        or lowered.startswith("not ")
        or lowered.startswith("no ")
    )


def summarize(rows: list[dict]) -> list[dict]:
    """Per-candidate-field fill statistics for already-normalized rows."""
    total = len(rows)
    summary: list[dict] = []
    for field in CANDIDATE_FIELDS:
        values = [_clean(row.get(field)) for row in rows]
        present = [value for value in values if value]
        absence_values = sorted({value for value in present if _encodes_absence(value)})
        summary.append(
            {
                "field": field,
                "total": total,
                "non_null": len(present),
                "fill_ratio": (len(present) / total) if total else 0.0,
                "distinct": len(set(present)),
                "values": Counter(present).most_common(60),
                "encodes_absence": bool(absence_values),
                "absence_values": absence_values,
            }
        )
    return summary


def _read_nhfr_rows(xlsx_path: Path) -> list[dict]:
    import openpyxl

    workbook = openpyxl.load_workbook(xlsx_path, read_only=True, data_only=True)
    try:
        worksheet = workbook[workbook.sheetnames[0]]
        rows = worksheet.iter_rows(values_only=True)
        header = next(rows)
        index = {
            NHFR_COLUMNS[str(col).strip()]: position
            for position, col in enumerate(header)
            if col is not None and str(col).strip() in NHFR_COLUMNS
        }
        normalized: list[dict] = []
        for raw in rows:
            if raw is None:
                continue
            normalized.append(
                {
                    key: _clean(raw[position]) if position < len(raw) else ""
                    for key, position in index.items()
                }
            )
        return normalized
    finally:
        workbook.close()


def _newest_nhfr_xlsx(raw_root: Path) -> Path:
    candidates = sorted((raw_root / "doh").rglob("*.xlsx"), key=lambda p: p.stat().st_mtime)
    if not candidates:
        raise SystemExit(f"No NHFR .xlsx release found under {raw_root / 'doh'}")
    return candidates[-1]


def render_report(xlsx_path: Path, summary: list[dict]) -> str:
    lines = [
        "# Capability signal audit — 2026-12-16",
        "",
        f"Source release: `{xlsx_path}` (preserved raw, read-only audit).",
        "PhilHealth candidate fields (`provider_category`, `benefit_package`,",
        "`accreditation_category`) are published accreditation fields; their",
        "fill ratios need a database count and are reported as not audited here",
        "when no NHFR row carries them (all-zero below).",
        "",
        "| Field | Non-null | Total | Fill ratio | Distinct | Encodes absence |",
        "|---|---|---|---|---|---|",
    ]
    for entry in summary:
        absence = "yes: " + ", ".join(entry["absence_values"]) if entry["encodes_absence"] else "no"
        lines.append(
            f"| `{entry['field']}` | {entry['non_null']} | {entry['total']} | "
            f"{entry['fill_ratio']:.4f} | {entry['distinct']} | {absence} |"
        )
    detail = next((e for e in summary if e["field"] == "facility_type_detail"), None)
    if detail is not None:
        lines += ["", "## `facility_type_detail` values (top 60)", ""]
        lines += [f"- `{value}` x {count}" for value, count in detail["values"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-root", type=Path, default=Path("var/raw"))
    parser.add_argument(
        "--out", type=Path, default=Path("var/reports/capability-audit-2026-12-16.md")
    )
    args = parser.parse_args(argv)
    xlsx_path = _newest_nhfr_xlsx(args.raw_root)
    rows = _read_nhfr_rows(xlsx_path)
    report = render_report(xlsx_path, summarize(rows))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(report, encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
