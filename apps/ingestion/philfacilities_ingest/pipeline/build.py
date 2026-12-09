"""One-command deterministic build orchestration (Phase 7).

``run_build`` is an orchestrator, not a second implementation of any stage:
``finalize_data`` already applies curated corrections and identity decisions,
runs geography/identity/fusion, reconciles campuses, and writes the coverage
census in dependency order. This module adds the provenance census and the
build manifest/verify gate around it, with a stage log. A dry run never
writes canonical rows (the campus coverage report file aside, as documented
in ``finalize_data``).
"""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from philfacilities_ingest.domain.audit import run_provenance_census
from philfacilities_ingest.pipeline.build_manifest import (
    collect_manifest,
    verify_manifest,
)
from philfacilities_ingest.pipeline.finalize import (
    DEFAULT_CAMPUS_ROOT,
    DEFAULT_COVERAGE_PATH,
    DEFAULT_CURATED_ROOT,
    finalize_data,
)


def _timed(name: str, func) -> tuple[str, dict[str, Any]]:
    started = time.perf_counter()
    try:
        result = func()
        return name, {
            "ok": True,
            "duration_seconds": round(time.perf_counter() - started, 3),
            "result": result,
        }
    except Exception as exc:
        return name, {
            "ok": False,
            "duration_seconds": round(time.perf_counter() - started, 3),
            "error": f"{type(exc).__name__}: {exc}",
        }


def run_build(
    session: Session,
    *,
    apply: bool = True,
    limit: int = 100_000,
    curated_path: Path | None = DEFAULT_CURATED_ROOT,
    campus_path: Path | None = DEFAULT_CAMPUS_ROOT,
    coverage_path: Path = DEFAULT_COVERAGE_PATH,
    manifest_output: Path | None = None,
    replay_manifest: Path | None = None,
    run_provenance: bool = True,
    only: set[str] | None = None,
) -> dict[str, Any]:
    """Run finalize, provenance census, manifest, and (on apply) verify.

    Returns a stage log; any stage failure stops later write stages and is
    surfaced as ``ok: False`` with the failing stage recorded. When
    ``manifest_output`` is given (apply mode), the manifest is written there
    and then verified against the live database.
    """

    stages: dict[str, Any] = {}
    ok = True

    name, outcome = _timed(
        "finalize_data",
        lambda: finalize_data(
            session,
            apply=apply,
            limit=limit,
            curated_path=curated_path,
            campus_path=campus_path,
            coverage_path=coverage_path,
            only=only,
        ),
    )
    stages[name] = outcome
    if not outcome["ok"]:
        return {"ok": False, "applied": apply, "stages": stages, "failed_stage": name}
    ok = ok and outcome["ok"]

    logical_hash: str | None = None
    counts: dict[str, Any] = {}
    if run_provenance:
        name, outcome = _timed(
            "provenance_census",
            lambda: run_provenance_census(session),
        )
        stages[name] = {
            "ok": outcome["ok"],
            "duration_seconds": outcome["duration_seconds"],
            "violations": outcome["result"]["violations"] if outcome["ok"] else None,
            "invariants": [
                {"id": item["id"], "count": item["count"]}
                for item in outcome["result"]["invariants"]
            ]
            if outcome["ok"]
            else outcome.get("error"),
        }
        if not outcome["ok"] or outcome["result"]["violations"]:
            ok = False

    name, outcome = _timed(
        "build_manifest_collect",
        lambda: collect_manifest(session),
    )
    if outcome["ok"]:
        document, errors = outcome["result"]
        logical_hash = document["logical_hash"]
        counts = document["counts"]
        stages[name] = {
            "ok": not errors,
            "duration_seconds": outcome["duration_seconds"],
            "logical_hash": logical_hash,
            "counts": counts,
            "errors": errors,
        }
        if errors:
            ok = False
    else:
        stages[name] = outcome
        ok = False

    verify_result: dict[str, Any] | None = None
    if apply and manifest_output is not None and ok:
        from philfacilities_ingest.pipeline.build_manifest import build_manifest

        name, outcome = _timed(
            "build_manifest_write",
            lambda: build_manifest(session, manifest_output, replay_manifest=replay_manifest),
        )
        stages[name] = {
            "ok": outcome["ok"],
            "duration_seconds": outcome["duration_seconds"],
            "output": str(manifest_output),
        }
        if outcome["ok"]:
            verify_result = verify_manifest(session, manifest_output)
            stages["build_verify"] = {"ok": verify_result["ok"], "errors": verify_result["errors"]}
            ok = ok and bool(verify_result["ok"])
        else:
            ok = False
    elif apply and manifest_output is not None:
        stages["build_manifest_write"] = {"ok": False, "skipped": "earlier stage failed"}
        ok = False

    return {
        "ok": ok,
        "applied": apply,
        "logical_hash": logical_hash,
        "counts": counts,
        "stages": stages,
        "verify": verify_result,
    }
