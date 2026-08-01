"""add APU library and pricing fields

Revision ID: 0002
Revises: 0001
Create Date: 2026-08-01 00:00:00.000000
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "code_counters",
        sa.Column("namespace", sa.String(length=80), nullable=False),
        sa.Column("next_value", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("namespace"),
    )

    with op.batch_alter_table("apus", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("scope", sa.String(length=30), nullable=False, server_default="general")
        )
        batch_op.add_column(sa.Column("project_id", sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column("source_apu_id", sa.Uuid(), nullable=True))
        batch_op.add_column(
            sa.Column(
                "classification",
                sa.String(length=50),
                nullable=True,
            )
        )
        batch_op.create_foreign_key(
            "fk_apus_project_id_projects", "projects", ["project_id"], ["id"]
        )
        batch_op.create_foreign_key(
            "fk_apus_source_apu_id_apus", "apus", ["source_apu_id"], ["id"]
        )
        batch_op.create_check_constraint(
            "ck_apus_classification",
            "classification IS NULL OR classification IN "
            "('preliminares', 'drenes_subdrenes', 'hidrosanitarias', 'cimentacion', "
            "'estructura_metalica', 'mamposteria', 'acabados', 'electrico', 'exteriores')",
        )
        batch_op.create_check_constraint(
            "ck_apus_scope_project",
            "(scope = 'general' AND project_id IS NULL) OR "
            "(scope = 'project' AND project_id IS NOT NULL)",
        )

    with op.batch_alter_table("apu_versions", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "indirect_rate",
                sa.Numeric(precision=18, scale=6),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "other_indirect_cents",
                sa.BigInteger(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(sa.Column("unit_price_cents", sa.BigInteger(), nullable=True))

    op.execute(
        "UPDATE apu_versions SET unit_price_cents = direct_cost_cents "
        "WHERE unit_price_cents IS NULL"
    )
    with op.batch_alter_table("apu_versions", schema=None) as batch_op:
        batch_op.alter_column("unit_price_cents", existing_type=sa.BigInteger(), nullable=False)

    with op.batch_alter_table("apu_components", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column(
                "input_quantity", sa.Numeric(precision=18, scale=6), nullable=True
            )
        )

    op.execute(
        """
        UPDATE apu_components
        SET input_quantity = CASE
            WHEN (
                SELECT category FROM resources
                WHERE resources.id = apu_components.resource_id
            ) IN ('equipment', 'labor')
            AND performance IS NOT NULL
            AND performance > 0
            THEN consumption_coefficient / performance
            ELSE consumption_coefficient
        END
        """
    )
    with op.batch_alter_table("apu_components", schema=None) as batch_op:
        batch_op.alter_column(
            "input_quantity",
            existing_type=sa.Numeric(precision=18, scale=6),
            nullable=False,
        )

    with op.batch_alter_table("budget_sections", schema=None) as batch_op:
        batch_op.add_column(sa.Column("classification", sa.String(length=50), nullable=True))
        batch_op.create_check_constraint(
            "ck_budget_sections_classification",
            "classification IS NULL OR classification IN "
            "('preliminares', 'drenes_subdrenes', 'hidrosanitarias', 'cimentacion', "
            "'estructura_metalica', 'mamposteria', 'acabados', 'electrico', 'exteriores')",
        )


def downgrade() -> None:
    with op.batch_alter_table("budget_sections", schema=None) as batch_op:
        batch_op.drop_constraint("ck_budget_sections_classification", type_="check")
        batch_op.drop_column("classification")

    with op.batch_alter_table("apu_components", schema=None) as batch_op:
        batch_op.drop_column("input_quantity")

    with op.batch_alter_table("apu_versions", schema=None) as batch_op:
        batch_op.drop_column("unit_price_cents")
        batch_op.drop_column("other_indirect_cents")
        batch_op.drop_column("indirect_rate")

    with op.batch_alter_table("apus", schema=None) as batch_op:
        batch_op.drop_constraint("ck_apus_scope_project", type_="check")
        batch_op.drop_constraint("ck_apus_classification", type_="check")
        batch_op.drop_constraint("fk_apus_source_apu_id_apus", type_="foreignkey")
        batch_op.drop_constraint("fk_apus_project_id_projects", type_="foreignkey")
        batch_op.drop_column("classification")
        batch_op.drop_column("source_apu_id")
        batch_op.drop_column("project_id")
        batch_op.drop_column("scope")

    op.drop_table("code_counters")
