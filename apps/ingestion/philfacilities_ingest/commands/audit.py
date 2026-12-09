"""Accuracy-audit commands: provenance census, sampling, calibration."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Annotated

import typer

from philfacilities_ingest.commands.support import _session
from philfacilities_ingest.domain.audit import (
    accuracy_report,
    agreement_report,
    build_frame,
    calibration_report,
    draw_sample,
    frame_hash,
    load_jsonl,
    run_provenance_census,
)
from philfacilities_ingest.pipeline.build_manifest import facility_key_map


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")


def provenance(
    output: Annotated[
        Path,
        typer.Option("--output", help="Write the provenance census JSON to this path."),
    ] = Path("var/reports/data-integrity/provenance.json"),
    manifest_hash: Annotated[
        str | None,
        typer.Option("--manifest-hash", help="Build logical hash to embed in the report."),
    ] = None,
) -> None:
    """Run provenance invariants P1-P10 as a census; nonzero counts fail."""

    engine, session = _session()
    try:
        report = run_provenance_census(session, manifest_hash=manifest_hash)
        _write_json(output, report)
        typer.echo(
            json.dumps(
                {
                    "output": str(output),
                    "ok": report["ok"],
                    "violations": report["violations"],
                    "invariants": [
                        {"id": item["id"], "count": item["count"]} for item in report["invariants"]
                    ],
                },
                indent=2,
                default=str,
            )
        )
        if not report["ok"]:
            raise typer.Exit(code=1)
    finally:
        session.close()
        engine.dispose()


def sample(
    n: Annotated[int, typer.Option("--n", min=1, help="Pilot/full-round sample size.")] = 100,
    seed: Annotated[
        int, typer.Option("--seed", help="Deterministic sampling seed (recorded in output).")
    ] = 20261203,
    output: Annotated[
        Path,
        typer.Option("--output", help="Write the drawn sample JSON to this path."),
    ] = Path("var/reports/data-integrity/phase-6/sample.json"),
) -> None:
    """Draw the stratified PPS pilot sample and write evidence packets."""

    engine, session = _session()
    try:
        frame = build_frame(session)
        drawn = draw_sample(frame, n, seed=seed)
        frame_strata = Counter(row["stratum"] for row in frame)
        for row in drawn:
            row["frame_stratum_n"] = frame_strata[row["stratum"]]
        keys = facility_key_map(session)
        id_by_key = {key: facility_id for facility_id, key in keys.items()}
        records = []
        for row in drawn:
            facility_id = id_by_key.get(row["facility_key"])
            packet = {
                "canonical": {
                    "display_name": row["display_name"],
                    "facility_type": row["facility_type"],
                    "facility_subtype": row["facility_subtype"],
                    "ownership": row["ownership"],
                    "record_status": row["record_status"],
                    "psgc_code": row["psgc_code"],
                    "geometry_cell": row["geometry_cell"],
                },
                "source_refs": row["facility_key"].split("|")
                if "|" in row["facility_key"]
                else [row["facility_key"]],
                "facility_id": str(facility_id) if facility_id else row["facility_id"],
            }
            records.append({**row, "evidence_packet": packet})
        payload = {
            "schema_version": 1,
            "seed": seed,
            "n_requested": n,
            "n_drawn": len(records),
            "frame_size": len(frame),
            "frame_hash": frame_hash(frame),
            "strata_frame_counts": dict(sorted(frame_strata.items())),
            "records": records,
            "gold_label_fields": [
                "display_name",
                "facility_type",
                "location",
                "record_status",
                "ownership",
                "campus_membership",
            ],
            "instructions": (
                "Two reviewers label each record independently per field "
                "(correct/incorrect) with an evidence URL and reviewer role; "
                "disagreements are adjudicated by a third reviewer. See "
                ".plan/data-integrity/03-verification-program.md section 3.4."
            ),
        }
        _write_json(output, payload)
        typer.echo(
            json.dumps(
                {
                    "output": str(output),
                    "n_drawn": len(records),
                    "frame_size": len(frame),
                    "frame_hash": payload["frame_hash"],
                    "seed": seed,
                },
                indent=2,
            )
        )
    finally:
        session.close()
        engine.dispose()


def _load_weights(sample_path: Path | None) -> tuple[dict[str, dict], dict[str, int]]:
    if sample_path is None:
        return {}, {}
    payload = json.loads(sample_path.read_text(encoding="utf-8"))
    weights = {row["facility_key"]: row for row in payload.get("records", [])}
    strata = {
        str(name): int(count) for name, count in (payload.get("strata_frame_counts") or {}).items()
    }
    return weights, strata


def accuracy(
    labels: Annotated[Path, typer.Option("--labels", help="Gold label JSONL file.")],
    sample_path: Annotated[
        Path | None,
        typer.Option("--sample", help="Sample JSON from `audit sample` for design weights."),
    ] = None,
    output: Annotated[
        Path,
        typer.Option("--output", help="Write the accuracy report JSON to this path."),
    ] = Path("var/reports/data-integrity/phase-6/accuracy.json"),
) -> None:
    """Compute weighted per-field accuracy estimates with confidence intervals."""

    rows = load_jsonl(labels)
    weights, strata = _load_weights(sample_path)
    report = accuracy_report(rows, weights=weights or None, frame_strata=strata or None)
    _write_json(output, report)
    typer.echo(
        json.dumps({"output": str(output), "fields": report["fields"]}, indent=2, default=str)
    )


def agreement(
    labels: Annotated[Path, typer.Option("--labels", help="Gold label JSONL file.")],
    output: Annotated[
        Path,
        typer.Option("--output", help="Write the inter-rater agreement JSON to this path."),
    ] = Path("var/reports/data-integrity/phase-6/agreement.json"),
) -> None:
    """Report Cohen's kappa / Krippendorff's alpha per field from gold labels."""

    rows = load_jsonl(labels)
    report = agreement_report(rows)
    _write_json(output, report)
    typer.echo(
        json.dumps({"output": str(output), "fields": report["fields"]}, indent=2, default=str)
    )


def llm_calibration(
    labels: Annotated[Path, typer.Option("--labels", help="Human gold label JSONL file.")],
    predictions: Annotated[
        Path, typer.Option("--predictions", help="LLM prediction JSONL file (abstain allowed).")
    ],
    output: Annotated[
        Path,
        typer.Option("--output", help="Write the calibration report JSON to this path."),
    ] = Path("var/reports/data-integrity/phase-6/calibration.json"),
) -> None:
    """Calibrate LLM predictions against gold labels; never treats LLM as truth."""

    gold = load_jsonl(labels)
    preds = load_jsonl(predictions)
    report = calibration_report(gold, preds)
    _write_json(output, report)
    typer.echo(
        json.dumps({"output": str(output), "fields": report["fields"]}, indent=2, default=str)
    )
