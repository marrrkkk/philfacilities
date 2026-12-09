"""Allow the internal ``curated`` source authority.

Reviewed corrections, identity decisions, and campus manifests are project-owned
inputs, not a government or community publisher. They need their own authority
level so fusion can rank a confirmed review above an official claim without
pretending the maintainers are an external source.

Revision ID: 0044_curated_authority
Revises: 0043_location_current_psgc
Create Date: 2026-12-03
"""

from __future__ import annotations

from alembic import op
from sqlalchemy import text

revision = "0044_curated_authority"
down_revision = "0043_location_current_psgc"
branch_labels = None
depends_on = None

CONSTRAINT = "ck_datasets_authority_level_allowed"
OLD_CHECK = "authority_level IN ('official', 'community', 'synthetic', 'unknown')"
NEW_CHECK = "authority_level IN ('official', 'community', 'synthetic', 'unknown', 'curated')"


def upgrade() -> None:
    # ``op.f`` marks the name as final so the metadata naming convention does not
    # prefix it a second time when Alembic builds the DROP statement.
    op.drop_constraint(op.f(CONSTRAINT), "datasets", schema="source", type_="check")
    op.create_check_constraint(op.f(CONSTRAINT), "datasets", NEW_CHECK, schema="source")


def downgrade() -> None:
    bind = op.get_bind()
    curated = bind.execute(
        text("SELECT count(*) FROM source.datasets WHERE authority_level = 'curated'")
    ).scalar_one()
    if curated:
        raise RuntimeError(
            "Refusing to remove the curated authority level while curated datasets exist. "
            "Delete or reclassify them deliberately, including their releases, before "
            "downgrading."
        )
    op.drop_constraint(op.f(CONSTRAINT), "datasets", schema="source", type_="check")
    op.create_check_constraint(op.f(CONSTRAINT), "datasets", OLD_CHECK, schema="source")
