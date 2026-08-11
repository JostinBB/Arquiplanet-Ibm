"""enforce document tag project scope

Revision ID: 0011
Revises: 0010
Create Date: 2026-08-10 00:00:00.000000
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


NAMING_CONVENTION = {
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
}


def _foreign_key_name(columns: tuple[str, ...], fallback: str) -> str:
    inspector = sa.inspect(op.get_bind())
    for foreign_key in inspector.get_foreign_keys("project_document_tags"):
        if tuple(foreign_key["constrained_columns"]) == columns:
            return foreign_key["name"] or fallback
    raise RuntimeError(f"Missing project_document_tags foreign key: {columns}")


def _add_tag_parent_unique() -> None:
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table(
            "document_tags",
            recreate="always",
            naming_convention=NAMING_CONVENTION,
        ) as batch:
            batch.create_unique_constraint(
                "uq_document_tags_id_project", ["id", "project_id"]
            )
    else:
        op.create_unique_constraint(
            "uq_document_tags_id_project",
            "document_tags",
            ["id", "project_id"],
        )


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.drop_constraint(
            "fk_project_documents_folder_scope",
            "project_documents",
            type_="foreignkey",
        )
        op.drop_constraint(
            "fk_project_folders_parent_scope",
            "project_folders",
            type_="foreignkey",
        )
        op.create_foreign_key(
            "fk_project_folders_parent_scope",
            "project_folders",
            "project_folders",
            ["parent_id", "project_id", "category_id"],
            ["id", "project_id", "category_id"],
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        )
        op.create_foreign_key(
            "fk_project_documents_folder_scope",
            "project_documents",
            "project_folders",
            ["folder_id", "project_id", "category_id"],
            ["id", "project_id", "category_id"],
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        )
    _add_tag_parent_unique()
    op.add_column(
        "project_document_tags",
        sa.Column("project_id", sa.Uuid(), nullable=True),
    )
    op.execute(
        sa.text(
            "UPDATE project_document_tags SET project_id = "
            "(SELECT project_id FROM project_documents "
            "WHERE project_documents.id = project_document_tags.document_id)"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM project_document_tags WHERE NOT EXISTS ("
            "SELECT 1 FROM document_tags WHERE "
            "document_tags.id = project_document_tags.tag_id AND "
            "document_tags.project_id = project_document_tags.project_id)"
        )
    )
    document_fk = _foreign_key_name(
        ("document_id",),
        "fk_project_document_tags_document_id_project_documents",
    )
    tag_fk = _foreign_key_name(
        ("tag_id",),
        "fk_project_document_tags_tag_id_document_tags",
    )
    with op.batch_alter_table(
        "project_document_tags",
        recreate="always" if op.get_bind().dialect.name == "sqlite" else "auto",
        naming_convention=NAMING_CONVENTION,
    ) as batch:
        batch.drop_constraint(document_fk, type_="foreignkey")
        batch.drop_constraint(tag_fk, type_="foreignkey")
        batch.alter_column("project_id", existing_type=sa.Uuid(), nullable=False)
        batch.create_foreign_key(
            "fk_project_document_tags_document_scope",
            "project_documents",
            ["document_id", "project_id"],
            ["id", "project_id"],
            ondelete="CASCADE",
        )
        batch.create_foreign_key(
            "fk_project_document_tags_tag_scope",
            "document_tags",
            ["tag_id", "project_id"],
            ["id", "project_id"],
            ondelete="CASCADE",
        )


def downgrade() -> None:
    with op.batch_alter_table(
        "project_document_tags",
        recreate="always" if op.get_bind().dialect.name == "sqlite" else "auto",
        naming_convention=NAMING_CONVENTION,
    ) as batch:
        batch.drop_constraint(
            "fk_project_document_tags_document_scope", type_="foreignkey"
        )
        batch.drop_constraint("fk_project_document_tags_tag_scope", type_="foreignkey")
        batch.create_foreign_key(
            "fk_project_document_tags_document_id_project_documents",
            "project_documents",
            ["document_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.create_foreign_key(
            "fk_project_document_tags_tag_id_document_tags",
            "document_tags",
            ["tag_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch.drop_column("project_id")
    if op.get_bind().dialect.name == "sqlite":
        with op.batch_alter_table(
            "document_tags",
            recreate="always",
            naming_convention=NAMING_CONVENTION,
        ) as batch:
            batch.drop_constraint("uq_document_tags_id_project", type_="unique")
    else:
        op.drop_constraint(
            "uq_document_tags_id_project", "document_tags", type_="unique"
        )
