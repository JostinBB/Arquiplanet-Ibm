"""add professional project foundation

Revision ID: 0009
Revises: 0008
Create Date: 2026-08-09 00:00:00.000000
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


FK_NAMING_CONVENTION = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def _add_location_metadata(table_name: str, *, parish: bool = False) -> None:
    with op.batch_alter_table(
        table_name,
        naming_convention=FK_NAMING_CONVENTION,
    ) as batch:
        batch.add_column(sa.Column("official_code", sa.String(12), nullable=True))
        batch.add_column(sa.Column("source_release_id", sa.Uuid(), nullable=True))
        batch.add_column(
            sa.Column(
                "is_active",
                sa.Boolean(),
                nullable=False,
                server_default=sa.true(),
            )
        )
        batch.add_column(sa.Column("search_name", sa.String(160), nullable=True))
        if parish:
            batch.drop_constraint("uq_parish_canton_name", type_="unique")
            batch.add_column(
                sa.Column(
                    "parish_type",
                    sa.String(20),
                    nullable=False,
                    server_default="unspecified",
                )
            )
        batch.create_foreign_key(
            f"fk_{table_name}_source_release_id_location_catalog_releases",
            "location_catalog_releases",
            ["source_release_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_unique_constraint(
            f"uq_{table_name}_official_code",
            ["official_code"],
        )
        if parish:
            batch.create_unique_constraint(
                "uq_parish_canton_name_official_code",
                ["canton_id", "name", "official_code"],
            )
        batch.create_index(f"ix_{table_name}_source_release_id", ["source_release_id"])
        batch.create_index(f"ix_{table_name}_is_active", ["is_active"])
        batch.create_index(f"ix_{table_name}_search_name", ["search_name"])

    op.execute(
        sa.text(f"UPDATE {table_name} SET search_name = lower(name)")
    )
    with op.batch_alter_table(table_name) as batch:
        batch.alter_column("search_name", existing_type=sa.String(160), nullable=False)


def upgrade() -> None:
    op.create_table(
        "clients",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("display_number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("client_type", sa.String(20), nullable=False),
        sa.Column("identification", sa.String(30), nullable=True),
        sa.Column("email", sa.String(254), nullable=True),
        sa.Column("phone", sa.String(40), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_timestamps(),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "client_type IN ('person', 'company')",
            name="ck_clients_type",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("identification", name="uq_clients_identification"),
    )
    op.create_index("ix_clients_display_number", "clients", ["display_number"])
    op.create_index("ix_clients_name", "clients", ["name"])

    op.create_table(
        "location_catalog_releases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("source_name", sa.String(160), nullable=False),
        sa.Column("version", sa.String(40), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=False),
        sa.Column("checksum", sa.String(64), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("version", name="uq_location_catalog_releases_version"),
        sa.UniqueConstraint("checksum", name="uq_location_catalog_releases_checksum"),
    )

    op.create_table(
        "project_types",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(50), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_project_types_key"),
        sa.UniqueConstraint("sort_order", name="uq_project_types_sort_order"),
    )
    op.create_index("ix_project_types_key", "project_types", ["key"])
    op.create_index("ix_project_types_is_active", "project_types", ["is_active"])

    op.create_table(
        "project_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(80), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("project_type_id", sa.Uuid(), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["project_type_id"],
            ["project_types.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_project_templates_key"),
    )
    op.create_index("ix_project_templates_key", "project_templates", ["key"])
    op.create_index(
        "ix_project_templates_project_type_id",
        "project_templates",
        ["project_type_id"],
    )
    op.create_index(
        "ix_project_templates_is_active",
        "project_templates",
        ["is_active"],
    )

    op.create_table(
        "project_template_sections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("template_id", sa.Uuid(), nullable=False),
        sa.Column("work_classification_id", sa.Uuid(), nullable=False),
        sa.Column("name_override", sa.String(255), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["project_templates.id"],
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["work_classification_id"],
            ["work_classifications.id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "template_id",
            "work_classification_id",
            name="uq_template_classification",
        ),
    )
    op.create_index(
        "ix_project_template_sections_template_id",
        "project_template_sections",
        ["template_id"],
    )
    op.create_index(
        "ix_project_template_sections_work_classification_id",
        "project_template_sections",
        ["work_classification_id"],
    )

    for table_name in ("countries", "provinces", "cantons"):
        _add_location_metadata(table_name)
    _add_location_metadata("parishes", parish=True)

    with op.batch_alter_table(
        "projects",
        naming_convention=FK_NAMING_CONVENTION,
    ) as batch:
        batch.add_column(sa.Column("client_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("responsible_name", sa.String(255), nullable=True))
        batch.add_column(sa.Column("project_type_id", sa.Uuid(), nullable=True))
        batch.add_column(sa.Column("approx_area", sa.Numeric(18, 6), nullable=True))
        batch.add_column(sa.Column("floor_count", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("tentative_start_date", sa.Date(), nullable=True))
        batch.create_foreign_key(
            "fk_projects_client_id_clients",
            "clients",
            ["client_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_foreign_key(
            "fk_projects_project_type_id_project_types",
            "project_types",
            ["project_type_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch.create_index("ix_projects_client_id", ["client_id"])
        batch.create_index("ix_projects_project_type_id", ["project_type_id"])
        batch.create_check_constraint(
            "ck_projects_area_positive",
            "approx_area IS NULL OR approx_area > 0",
        )
        batch.create_check_constraint(
            "ck_projects_floor_count_positive",
            "floor_count IS NULL OR floor_count > 0",
        )


def _drop_location_metadata(table_name: str, *, parish: bool = False) -> None:
    with op.batch_alter_table(
        table_name,
        naming_convention=FK_NAMING_CONVENTION,
    ) as batch:
        batch.drop_index(f"ix_{table_name}_search_name")
        batch.drop_index(f"ix_{table_name}_is_active")
        batch.drop_index(f"ix_{table_name}_source_release_id")
        batch.drop_constraint(f"uq_{table_name}_official_code", type_="unique")
        if parish:
            batch.drop_constraint(
                "uq_parish_canton_name_official_code",
                type_="unique",
            )
        batch.drop_constraint(
            f"fk_{table_name}_source_release_id_location_catalog_releases",
            type_="foreignkey",
        )
        if parish:
            batch.drop_column("parish_type")
        batch.drop_column("search_name")
        batch.drop_column("is_active")
        batch.drop_column("source_release_id")
        batch.drop_column("official_code")
        if parish:
            batch.create_unique_constraint(
                "uq_parish_canton_name",
                ["canton_id", "name"],
            )


def downgrade() -> None:
    with op.batch_alter_table(
        "projects",
        naming_convention=FK_NAMING_CONVENTION,
    ) as batch:
        batch.drop_constraint("ck_projects_floor_count_positive", type_="check")
        batch.drop_constraint("ck_projects_area_positive", type_="check")
        batch.drop_index("ix_projects_project_type_id")
        batch.drop_index("ix_projects_client_id")
        batch.drop_constraint(
            "fk_projects_project_type_id_project_types",
            type_="foreignkey",
        )
        batch.drop_constraint("fk_projects_client_id_clients", type_="foreignkey")
        batch.drop_column("tentative_start_date")
        batch.drop_column("floor_count")
        batch.drop_column("approx_area")
        batch.drop_column("project_type_id")
        batch.drop_column("responsible_name")
        batch.drop_column("client_id")

    _drop_location_metadata("parishes", parish=True)
    for table_name in ("cantons", "provinces", "countries"):
        _drop_location_metadata(table_name)

    op.drop_table("project_template_sections")
    op.drop_table("project_templates")
    op.drop_table("project_types")
    op.drop_table("location_catalog_releases")
    op.drop_table("clients")
