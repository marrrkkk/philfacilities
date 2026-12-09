"""CLI commands for versioned curated corrections."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from philfacilities_ingest.commands.support import _session
from philfacilities_ingest.domain.curated import (
    DEFAULT_CURATED_ROOT,
    CuratedError,
    apply_curated,
    validate_curated,
)


def curated_validate(
    path: Annotated[
        Path,
        typer.Option(
            "--path",
            help="Curated root, corrections directory, or one JSONL file.",
        ),
    ] = DEFAULT_CURATED_ROOT,
    only: Annotated[
        list[str] | None,
        typer.Option(
            "--only",
            help="Curated input kind to validate: corrections or identity.",
        ),
    ] = None,
    schema: Annotated[
        Path | None,
        typer.Option(
            "--schema",
            help="Override the correction JSON Schema path.",
        ),
    ] = None,
) -> None:
    """Validate curated files, exact refs, vocabulary, and current values."""

    engine, session = _session()
    try:
        result = validate_curated(session, path, only=only or ["corrections"], schema_path=schema)
        typer.echo(json.dumps(result, indent=2, default=str))
    except CuratedError as exc:
        session.rollback()
        typer.echo(json.dumps(exc.as_dict(), indent=2, default=str))
        raise typer.Exit(code=1) from exc
    finally:
        session.close()
        engine.dispose()


def curated_apply(
    path: Annotated[
        Path,
        typer.Option(
            "--path",
            help="Curated root, corrections directory, or one JSONL file.",
        ),
    ] = DEFAULT_CURATED_ROOT,
    only: Annotated[
        list[str] | None,
        typer.Option(
            "--only",
            help="Curated input kind to apply: corrections or identity.",
        ),
    ] = None,
    apply: Annotated[
        bool,
        typer.Option(
            "--apply/--dry-run",
            help="Write the reviewed corrections. The default is a dry run.",
        ),
    ] = False,
    schema: Annotated[
        Path | None,
        typer.Option(
            "--schema",
            help="Override the correction JSON Schema path.",
        ),
    ] = None,
) -> None:
    """Apply reviewed corrections as curated assertions and change events.

    The original source value is never rewritten. Each applied correction gets a
    curated source record, a confirmed assertion, a canonical field update, and
    one public change event. A second identical run is a no-op and reuses the
    same deterministic release.
    """

    engine, session = _session()
    try:
        result = apply_curated(
            session,
            path,
            only=only or ["corrections"],
            apply=apply,
            schema_path=schema,
        )
        if apply:
            session.commit()
            result["committed"] = True
        typer.echo(json.dumps(result, indent=2, default=str))
    except CuratedError as exc:
        session.rollback()
        typer.echo(json.dumps(exc.as_dict(), indent=2, default=str))
        raise typer.Exit(code=1) from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()
