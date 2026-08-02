"""repair demo classification and add APU scope indexes

Revision ID: 0004
Revises: 0003
Create Date: 2026-08-01 00:00:00.000000
"""
from collections.abc import Sequence

from alembic import op


revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("ix_apus_project_id", "apus", ["project_id"], unique=False, if_not_exists=True)
    op.create_index(
        "ix_apus_source_apu_id",
        "apus",
        ["source_apu_id"],
        unique=False,
        if_not_exists=True,
    )
    op.execute(
        """
        UPDATE apus
        SET classification = 'cimentacion'
        WHERE classification IS NULL
          AND code = 'APU-001'
          AND EXISTS (
              SELECT 1
              FROM apu_versions
              JOIN budget_items ON budget_items.apu_version_id = apu_versions.id
              JOIN budget_sections ON budget_sections.id = budget_items.section_id
              JOIN budgets ON budgets.id = budget_sections.budget_id
              JOIN projects ON projects.id = budgets.project_id
              WHERE apu_versions.apu_id = apus.id
                AND projects.code = 'PRJ-001'
                AND budget_sections.code = '01'
          )
        """
    )
    op.execute(
        """
        UPDATE budget_sections
        SET classification = 'cimentacion'
        WHERE classification IS NULL
          AND code = '01'
          AND EXISTS (
              SELECT 1
              FROM budgets
              JOIN projects ON projects.id = budgets.project_id
              JOIN budget_items ON budget_items.section_id = budget_sections.id
              JOIN apu_versions ON apu_versions.id = budget_items.apu_version_id
              JOIN apus ON apus.id = apu_versions.apu_id
              WHERE budgets.id = budget_sections.budget_id
                AND projects.code = 'PRJ-001'
                AND apus.code = 'APU-001'
          )
        """
    )


def downgrade() -> None:
    op.drop_index("ix_apus_source_apu_id", table_name="apus", if_exists=True)
    op.drop_index("ix_apus_project_id", table_name="apus", if_exists=True)
