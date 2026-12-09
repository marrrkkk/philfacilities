"""CLI commands for reviewed campus manifests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from philfacilities_ingest.commands.support import _session
from philfacilities_ingest.domain.campus import (
    DEFAULT_CAMPUS_ROOT,
    CampusError,
    campus_coverage_report,
    load_campus_manifests,
    reconcile_campuses,
)


def campus_validate(
    path: Annotated[
        Path,
        typer.Option("--path", help="Campus manifest file or directory."),
    ] = DEFAULT_CAMPUS_ROOT,
    schema: Annotated[
        Path | None,
        typer.Option("--schema", help="Override the campus JSON Schema path."),
    ] = None,
) -> None:
    """Validate campus manifests without touching the database."""

    try:
        manifests = load_campus_manifests(path, schema_path=schema)
    except CampusError as exc:
        typer.echo(json.dumps(exc.as_dict(), indent=2, default=str))
        raise typer.Exit(code=1) from exc
    typer.echo(
        json.dumps(
            {
                "ok": True,
                "manifests": len(manifests),
                "campuses": [
                    {
                        "campus_key": manifest.campus_key,
                        "status": manifest.status,
                        "units": len(manifest.units),
                        "sha256": manifest.sha256,
                    }
                    for manifest in manifests
                ],
            },
            indent=2,
        )
    )


def _run(
    *,
    path: Path,
    apply: bool,
    ingest_only: bool,
    schema: Path | None,
) -> None:
    engine, session = _session()
    try:
        result = reconcile_campuses(
            session,
            path,
            apply=apply,
            ingest_only=ingest_only,
            schema_path=schema,
        )
        if apply:
            session.commit()
            result["committed"] = True
        typer.echo(json.dumps(result, indent=2, default=str))
    except CampusError as exc:
        session.rollback()
        typer.echo(json.dumps(exc.as_dict(), indent=2, default=str))
        raise typer.Exit(code=1) from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()


def campus_ingest(
    path: Annotated[
        Path,
        typer.Option("--path", help="Campus manifest file or directory."),
    ] = DEFAULT_CAMPUS_ROOT,
    apply: Annotated[
        bool,
        typer.Option(
            "--apply/--dry-run",
            help="Write the curated campus release and source links.",
        ),
    ] = False,
    schema: Annotated[
        Path | None,
        typer.Option("--schema", help="Override the campus JSON Schema path."),
    ] = None,
) -> None:
    """Resolve refs and write the curated campus release and source links.

    This stage creates no ``PARENT_OF`` edge and no location. It proves that the
    manifest resolves and gives the reconcile stage a durable release, source
    record, and source link for every parent and unit.
    """

    _run(path=path, apply=apply, ingest_only=True, schema=schema)


def campus_reconcile(
    path: Annotated[
        Path,
        typer.Option("--path", help="Campus manifest file or directory."),
    ] = DEFAULT_CAMPUS_ROOT,
    apply: Annotated[
        bool,
        typer.Option(
            "--apply/--dry-run",
            help="Write PSGC location rows and PARENT_OF edges.",
        ),
    ] = False,
    schema: Annotated[
        Path | None,
        typer.Option("--schema", help="Override the campus JSON Schema path."),
    ] = None,
) -> None:
    """Reconcile parent/child edges and PSGC inheritance after all merges."""

    _run(path=path, apply=apply, ingest_only=False, schema=schema)


def campus_coverage(
    path: Annotated[
        Path,
        typer.Option("--path", help="Campus manifest file or directory."),
    ] = DEFAULT_CAMPUS_ROOT,
    output: Annotated[
        Path,
        typer.Option("--output", help="Coverage report path."),
    ] = Path("var/reports/data-integrity/campus-coverage.json"),
    schema: Annotated[
        Path | None,
        typer.Option("--schema", help="Override the campus JSON Schema path."),
    ] = None,
) -> None:
    """Classify every known campus candidate and write a coverage report."""

    engine, session = _session()
    try:
        report = campus_coverage_report(session, path, schema_path=schema)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, default=str) + "\n", encoding="utf-8")
        typer.echo(
            json.dumps(
                {
                    "ok": True,
                    "output": str(output),
                    "summary": report["summary"],
                    "classes": report.get("classes"),
                    "linked_share_top_500": report.get("linked_share_top_500"),
                    "top_500_size": report.get("top_500_size"),
                    "candidates": len(report["candidates"]),
                    "unresolved": len(report.get("unresolved", [])),
                },
                indent=2,
                default=str,
            )
        )
    except CampusError as exc:
        session.rollback()
        typer.echo(json.dumps(exc.as_dict(), indent=2, default=str))
        raise typer.Exit(code=1) from exc
    finally:
        session.close()
        engine.dispose()
