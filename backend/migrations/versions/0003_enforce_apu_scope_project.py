"""enforce APU scope and project invariant

Revision ID: 0003
Revises: 0002
Create Date: 2026-08-01 00:00:00.000000
"""
from collections.abc import Sequence

from alembic import op


revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("apus", schema=None) as batch_op:
        batch_op.create_check_constraint(
            "ck_apus_scope_project",
            "(scope = 'general' AND project_id IS NULL) OR "
            "(scope = 'project' AND project_id IS NOT NULL)",
        )


def downgrade() -> None:
    with op.batch_alter_table("apus", schema=None) as batch_op:
        batch_op.drop_constraint("ck_apus_scope_project", type_="check")
