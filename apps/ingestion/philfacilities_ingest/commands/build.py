"""Build manifest and determinism verification commands."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from philfacilities_ingest.commands.support import _session
from philfacilities_ingest.pipeline.build import run_build
from philfacilities_ingest.pipeline.build_manifest import (
    BuildManifestError,
    build_manifest,
    verify_manifest,
)


def manifest(
    output: Annotated[
        Path,
        typer.Option(
            "--output",
            "-o",
            help="Write the build manifest to this JSON path.",
        ),
    ] = Path("var/reports/data-integrity/build-manifest.json"),
    replay_manifest: Annotated[
        Path | None,
        typer.Option(
            "--replay-manifest",
            help="Optional release replay manifest to record as an input.",
        ),
    ] = None,
) -> None:
    """Build a deterministic manifest of the published canonical snapshot."""

    engine, session = _session()
    try:
        document = build_manifest(
            session,
            output,
            replay_manifest=replay_manifest,
        )
        typer.echo(
            json.dumps(
                {
                    "output": str(output),
                    "logical_hash": document["logical_hash"],
                    "counts": document["counts"],
                },
                indent=2,
            )
        )
    except BuildManifestError as exc:
        typer.echo(
            json.dumps(
                {"ok": False, "code": exc.code, "message": str(exc), "details": exc.details},
                indent=2,
                default=str,
            )
        )
        raise typer.Exit(code=1) from exc
    finally:
        session.close()
        engine.dispose()


def verify(
    manifest_path: Annotated[
        Path,
        typer.Option(
            "--manifest",
            help="Path to the build manifest to verify.",
        ),
    ],
) -> None:
    """Verify a build manifest against the current database and inputs."""

    engine, session = _session()
    try:
        result = verify_manifest(session, manifest_path)
        typer.echo(json.dumps(result, indent=2, default=str))
        if not result["ok"]:
            raise typer.Exit(code=1)
    finally:
        session.close()
        engine.dispose()


def run(
    apply: Annotated[
        bool,
        typer.Option(
            "--apply/--dry-run",
            help="Apply the build stages. Default is a dry run.",
        ),
    ] = False,
    curated: Annotated[
        Path,
        typer.Option("--curated", help="Reviewed curated inputs root."),
    ] = Path("data/curated"),
    replay_manifest: Annotated[
        Path | None,
        typer.Option("--replay-manifest", help="Optional pinned replay manifest to record."),
    ] = None,
    manifest_output: Annotated[
        Path | None,
        typer.Option("--manifest-output", help="Write (apply mode) and verify the build manifest."),
    ] = None,
    limit: Annotated[int, typer.Option(min=1, help="Maximum rows per finalize pass.")] = 100_000,
) -> None:
    """Run the full deterministic build: finalize, provenance, manifest gate."""

    engine, session = _session()
    try:
        result = run_build(
            session,
            apply=apply,
            limit=limit,
            curated_path=curated,
            campus_path=curated / "campuses",
            manifest_output=manifest_output,
            replay_manifest=replay_manifest,
        )
        typer.echo(json.dumps(result, indent=2, default=str))
        if not result["ok"]:
            raise typer.Exit(code=1)
    finally:
        session.close()
        engine.dispose()
