"""Add the internal anonymous correction-suggestion review queue.

Revision ID: 0027_correction_suggestions
Revises: 0026_api_field_coverage_mv
Create Date: 2026-11-24

The baseline migration materialises the SQLAlchemy metadata, so a fresh database
already contains this table. This revision is idempotent for fresh installs and
adds the table to existing databases. The queue is internal-only: no public
endpoint reads it, and a submission never changes canonical or public data.
"""

from __future__ import annotations

from alembic import op
from philfacilities_core.db.models import CorrectionSuggestion
from sqlalchemy import inspect

revision = "0027_correction_suggestions"
down_revision = "0026_api_field_coverage_mv"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    if not inspector.has_table("correction_suggestions", schema="quality"):
        CorrectionSuggestion.__table__.create(bind=bind)  # type: ignore[attr-defined]


def downgrade() -> None:
    op.drop_table("correction_suggestions", schema="quality")
