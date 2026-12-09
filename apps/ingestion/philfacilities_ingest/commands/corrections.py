"""CLI commands for maintainer review of submitted correction suggestions.

The command bodies follow the match-candidate pattern: explicit reviewer, dry run
by default for writes that change canonical data, and private reviewer metadata
on the review queue row rather than on public change events.
"""

from __future__ import annotations

import json
import uuid
from typing import Annotated, Any

import typer

from philfacilities_ingest.commands.support import (
    _review_record as _review_record,
)
from philfacilities_ingest.commands.support import (
    _session as _session,
)
from philfacilities_ingest.domain.corrections import (
    CorrectionError,
    accept_correction,
    apply_correction,
    correction_status_counts,
    list_corrections,
    reject_correction,
)


def corrections_list(
    status: Annotated[
        str | None, typer.Option(help="pending, accepted, rejected, applied, or all")
    ] = "pending",
    limit: Annotated[int, typer.Option(min=1, max=500)] = 50,
) -> None:
    """List submitted corrections awaiting or having received maintainer review."""

    engine, session = _session()
    try:
        rows = list_corrections(session, status=status, limit=limit)
        counts = correction_status_counts(session)
        typer.echo("counts=" + json.dumps(counts))
        if not rows:
            typer.echo("No correction suggestions.")
            return
        for row in rows:
            proposed = (row.proposed_value or "").replace("\n", " ")[:80]
            typer.echo(
                f"{row.id} {row.status} facility={row.facility_id} "
                f"attribute={row.attribute_name} proposed={proposed!r} "
                f"created_at={row.created_at}"
            )
    finally:
        session.close()
        engine.dispose()


def _review_correction(
    action,
    suggestion_id: uuid.UUID,
    reviewer: str,
    note: str | None,
    **kwargs: Any,
) -> None:
    _review_record(action, suggestion_id, reviewer, note, CorrectionError, "status", **kwargs)


def corrections_accept(
    suggestion_id: uuid.UUID,
    reviewer: Annotated[str, typer.Option(help="Reviewer name or role identifier.")],
    evidence_url: Annotated[
        str,
        typer.Option(
            "--evidence-url",
            help="Absolute official URL that substantiates the proposed value.",
        ),
    ],
    note: Annotated[str | None, typer.Option(help="Reason for the decision.")] = None,
) -> None:
    """Accept a pending correction after checking its official evidence."""

    _review_correction(
        accept_correction,
        suggestion_id,
        reviewer,
        note,
        evidence_url=evidence_url,
    )


def corrections_reject(
    suggestion_id: uuid.UUID,
    reviewer: Annotated[str, typer.Option(help="Reviewer name or role identifier.")],
    note: Annotated[str | None, typer.Option(help="Reason for the decision.")] = None,
) -> None:
    """Reject a pending correction and keep it as review history."""

    _review_correction(reject_correction, suggestion_id, reviewer, note)


def corrections_apply(
    suggestion_id: uuid.UUID,
    reviewer: Annotated[str, typer.Option(help="Reviewer name or role identifier.")],
    apply: Annotated[
        bool,
        typer.Option(
            "--apply/--dry-run",
            help="Apply the reviewed correction. The default is a dry run.",
        ),
    ] = False,
) -> None:
    """Apply an accepted correction as a new source-backed assertion and change event.

    The original source value is never overwritten: the reviewed value becomes a
    separate human-confirmed claim plus a canonical field update. The reviewer's
    name stays on the private suggestion row; the public change event uses a
    non-personal label derived from the suggestion id.
    """

    engine, session = _session()
    try:
        result = apply_correction(
            session,
            suggestion_id,
            reviewer=reviewer,
            dry_run=not apply,
        )
        if apply:
            # Rebuild derived fusions for this facility so the review-confirmed
            # assertion is visible in the field-fusion table immediately.
            from philfacilities_ingest.domain.fusion import (
                build_attribute_fusions,
            )

            build_attribute_fusions(
                session,
                facility_ids={uuid.UUID(result["facility_id"])},
                multi_source_only=False,
            )
            result["fusion_recomputed"] = True
            session.commit()
        else:
            session.rollback()
        typer.echo(json.dumps(result, indent=2, default=str))
    except CorrectionError as exc:
        session.rollback()
        typer.echo(f"Apply failed: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
        engine.dispose()
