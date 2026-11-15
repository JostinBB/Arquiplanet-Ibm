"""add normalized warehouse ledger schema

Revision ID: 0006
Revises: 0005
Create Date: 2026-08-04 00:00:00.000000
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("resources") as batch:
        batch.add_column(sa.Column("inventory_policy", sa.String(20), nullable=True))
    op.execute(
        "UPDATE resources SET inventory_policy = CASE category "
        "WHEN 'material' THEN 'stockable' "
        "WHEN 'auxiliary' THEN 'stockable' "
        "ELSE 'non_stock' END"
    )
    with op.batch_alter_table("resources") as batch:
        batch.alter_column("inventory_policy", nullable=False)
        batch.create_check_constraint(
            "ck_resources_inventory_policy",
            "inventory_policy IN ('stockable', 'returnable', 'non_stock')",
        )

    op.create_table(
        "warehouses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("display_number", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(50), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("canton_id", sa.Uuid(), nullable=False),
        sa.Column("parish_id", sa.Uuid(), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["canton_id"], ["cantons.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parish_id"], ["parishes.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("canton_id", "parish_id", "name", name="uq_warehouses_location_name"),
    )
    op.create_index("ix_warehouses_display_number", "warehouses", ["display_number"])
    op.create_index("ix_warehouses_code", "warehouses", ["code"])
    op.create_index("ix_warehouses_canton_id", "warehouses", ["canton_id"])
    op.create_index("ix_warehouses_parish_id", "warehouses", ["parish_id"])
    op.create_index(
        "uq_warehouses_canton_name_without_parish",
        "warehouses",
        ["canton_id", "name"],
        unique=True,
        postgresql_where=sa.text("parish_id IS NULL"),
        sqlite_where=sa.text("parish_id IS NULL"),
    )

    op.create_table(
        "warehouse_projects",
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("warehouse_id", "project_id"),
    )
    op.create_index(
        "uq_warehouse_projects_default_project",
        "warehouse_projects",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
        sqlite_where=sa.text("is_default = 1"),
    )

    op.create_table(
        "inventory_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("display_number", sa.Integer(), nullable=False),
        sa.Column("document_type", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("project_id", sa.Uuid(), nullable=True),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(255), nullable=True),
        sa.Column("responsible", sa.String(255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("reverses_document_id", sa.Uuid(), nullable=True),
        sa.Column("posted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "document_type IN ('receipt', 'transfer', 'consumption', 'return', "
            "'adjustment_in', 'adjustment_out', 'reversal')",
            name="ck_inventory_documents_type",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'posted', 'reversed')",
            name="ck_inventory_documents_status",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["reverses_document_id"], ["inventory_documents.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inventory_documents_display_number", "inventory_documents", ["display_number"])
    op.create_index("ix_inventory_documents_document_type", "inventory_documents", ["document_type"])
    op.create_index("ix_inventory_documents_status", "inventory_documents", ["status"])
    op.create_index("ix_inventory_documents_project_id", "inventory_documents", ["project_id"])

    op.create_table(
        "inventory_movements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("warehouse_id", sa.Uuid(), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("budget_item_id", sa.Uuid(), nullable=True),
        sa.Column("quantity_delta", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_cost_cents", sa.BigInteger(), nullable=True),
        sa.Column("total_cost_cents", sa.BigInteger(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("quantity_delta != 0", name="ck_inventory_movements_quantity_nonzero"),
        sa.CheckConstraint(
            "unit_cost_cents IS NULL OR unit_cost_cents >= 0",
            name="ck_inventory_movements_unit_cost_nonnegative",
        ),
        sa.CheckConstraint(
            "total_cost_cents IS NULL OR total_cost_cents >= 0",
            name="ck_inventory_movements_total_cost_nonnegative",
        ),
        sa.ForeignKeyConstraint(["document_id"], ["inventory_documents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["warehouse_id"], ["warehouses.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["resource_id"], ["resources.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["budget_item_id"], ["budget_items.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_inventory_movements_document_id", "inventory_movements", ["document_id"])
    op.create_index("ix_inventory_movements_warehouse_id", "inventory_movements", ["warehouse_id"])
    op.create_index("ix_inventory_movements_resource_id", "inventory_movements", ["resource_id"])
    op.create_index("ix_inventory_movements_budget_item_id", "inventory_movements", ["budget_item_id"])


def downgrade() -> None:
    op.drop_index("ix_inventory_movements_budget_item_id", table_name="inventory_movements")
    op.drop_index("ix_inventory_movements_resource_id", table_name="inventory_movements")
    op.drop_index("ix_inventory_movements_warehouse_id", table_name="inventory_movements")
    op.drop_index("ix_inventory_movements_document_id", table_name="inventory_movements")
    op.drop_table("inventory_movements")

    op.drop_index("ix_inventory_documents_project_id", table_name="inventory_documents")
    op.drop_index("ix_inventory_documents_status", table_name="inventory_documents")
    op.drop_index("ix_inventory_documents_document_type", table_name="inventory_documents")
    op.drop_index("ix_inventory_documents_display_number", table_name="inventory_documents")
    op.drop_table("inventory_documents")

    op.drop_index("uq_warehouse_projects_default_project", table_name="warehouse_projects")
    op.drop_table("warehouse_projects")

    op.drop_index("uq_warehouses_canton_name_without_parish", table_name="warehouses")
    op.drop_index("ix_warehouses_parish_id", table_name="warehouses")
    op.drop_index("ix_warehouses_canton_id", table_name="warehouses")
    op.drop_index("ix_warehouses_code", table_name="warehouses")
    op.drop_index("ix_warehouses_display_number", table_name="warehouses")
    op.drop_table("warehouses")

    with op.batch_alter_table("resources") as batch:
        batch.drop_constraint("ck_resources_inventory_policy", type_="check")
        batch.drop_column("inventory_policy")
