"""Shared read-state timestamp for stable aggregate ETags.

The three aggregate endpoints derive ``as_of`` from this row instead of
``now()`` so their bodies and ETags stay stable until the projections refresh.
The refresh hook updates the row only after every projection refresh succeeds.

Revision ID: 0041_api_perf_read_state
Revises: 0040_api_perf_statistics_coverage
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op

revision = "0041_api_perf_read_state"
down_revision = "0040_api_perf_aggregates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS stats.api_read_state (
            singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
            refreshed_at timestamptz NOT NULL
        )
        """
    )
    op.execute(
        "INSERT INTO stats.api_read_state (singleton, refreshed_at) "
        "SELECT true, now() WHERE NOT EXISTS (SELECT 1 FROM stats.api_read_state)"
    )


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS stats.api_read_state")
