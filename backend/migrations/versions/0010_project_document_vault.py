"""add normalized project document vault

Revision ID: 0010
Revises: 0009
Create Date: 2026-08-09 00:00:00.000000
"""
from collections.abc import Sequence
from datetime import datetime, timezone
from uuid import NAMESPACE_URL, uuid5

from alembic import op
import sqlalchemy as sa


revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


DOCUMENT_CATEGORIES: dict[str, tuple[str, str]] = {
    "cad": ("Planos CAD", "Planos DWG, DXF y otros archivos de dibujo técnico."),
    "bim": ("Modelos BIM/Revit", "Modelos RVT, RFA, IFC, NWC y NWD."),
    "costs": ("Presupuestos y costos", "Presupuestos, APUs, cotizaciones y análisis de precios."),
    "reports": ("Memorias e informes", "Memorias técnicas, informes y especificaciones."),
    "legal": ("Contratos y permisos", "Contratos, licencias, permisos y documentos legales."),
    "survey": ("Topografía y estudios", "Levantamientos, suelos y estudios del terreno."),
    "media": ("Fotos y renders", "Fotografías de obra, renders, recorridos y videos."),
    "schedule": ("Cronogramas", "Cronogramas, planificación y reportes de avance."),
    "deliverables": ("Entregables", "Versiones aprobadas y archivos entregados."),
    "other": ("Otros", "Archivos de la obra que no pertenecen a otra categoría."),
}


def _category_id(key: str) -> str:
    return uuid5(
        NAMESPACE_URL,
        f"arquiplanet:document-category:{key.casefold()}",
    ).hex


def upgrade() -> None:
    op.create_table(
        "document_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_document_categories_key"),
        sa.UniqueConstraint("name", name="uq_document_categories_name"),
        sa.UniqueConstraint("sort_order", name="uq_document_categories_sort_order"),
    )
    op.create_index("ix_document_categories_key", "document_categories", ["key"])
    op.create_index("ix_document_categories_is_active", "document_categories", ["is_active"])

    op.create_table(
        "project_folders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("normalized_name", sa.String(255), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("purge_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(deleted_at IS NULL AND purge_after IS NULL) OR "
            "(deleted_at IS NOT NULL AND purge_after IS NOT NULL)",
            name="ck_project_folders_trash_dates",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["category_id"], ["document_categories.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["parent_id", "project_id", "category_id"],
            ["project_folders.id", "project_folders.project_id", "project_folders.category_id"],
            name="fk_project_folders_parent_scope",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "id", "project_id", "category_id",
            name="uq_project_folders_id_project_category",
        ),
    )
    op.create_index("ix_project_folders_project_id", "project_folders", ["project_id"])
    op.create_index("ix_project_folders_category_id", "project_folders", ["category_id"])
    op.create_index("ix_project_folders_parent_id", "project_folders", ["parent_id"])
    op.create_index("ix_project_folders_deleted_at", "project_folders", ["deleted_at"])
    op.create_index("ix_project_folders_purge_after", "project_folders", ["purge_after"])
    op.create_index(
        "uq_project_folders_active_root_name",
        "project_folders",
        ["project_id", "category_id", "normalized_name"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL AND deleted_at IS NULL"),
        sqlite_where=sa.text("parent_id IS NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_project_folders_active_nested_name",
        "project_folders",
        ["project_id", "category_id", "parent_id", "normalized_name"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NOT NULL AND deleted_at IS NULL"),
        sqlite_where=sa.text("parent_id IS NOT NULL AND deleted_at IS NULL"),
    )

    op.create_table(
        "project_documents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("folder_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("normalized_title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("purge_after", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "(deleted_at IS NULL AND purge_after IS NULL) OR "
            "(deleted_at IS NOT NULL AND purge_after IS NOT NULL)",
            name="ck_project_documents_trash_dates",
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["category_id"], ["document_categories.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["folder_id", "project_id", "category_id"],
            ["project_folders.id", "project_folders.project_id", "project_folders.category_id"],
            name="fk_project_documents_folder_scope",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("id", "project_id", name="uq_project_documents_id_project"),
    )
    op.create_index("ix_project_documents_project_id", "project_documents", ["project_id"])
    op.create_index("ix_project_documents_category_id", "project_documents", ["category_id"])
    op.create_index("ix_project_documents_folder_id", "project_documents", ["folder_id"])
    op.create_index("ix_project_documents_deleted_at", "project_documents", ["deleted_at"])
    op.create_index("ix_project_documents_purge_after", "project_documents", ["purge_after"])
    op.create_index(
        "uq_project_documents_active_root_title",
        "project_documents",
        ["project_id", "category_id", "normalized_title"],
        unique=True,
        postgresql_where=sa.text("folder_id IS NULL AND deleted_at IS NULL"),
        sqlite_where=sa.text("folder_id IS NULL AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_project_documents_active_nested_title",
        "project_documents",
        ["project_id", "category_id", "folder_id", "normalized_title"],
        unique=True,
        postgresql_where=sa.text("folder_id IS NOT NULL AND deleted_at IS NULL"),
        sqlite_where=sa.text("folder_id IS NOT NULL AND deleted_at IS NULL"),
    )

    op.create_table(
        "project_document_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("revision_number", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(255), nullable=False),
        sa.Column("safe_extension", sa.String(20), nullable=False),
        sa.Column("media_type", sa.String(150), nullable=False),
        sa.Column("storage_key", sa.String(500), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("note", sa.String(500), nullable=True),
        sa.Column("uploaded_by", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "revision_number > 0",
            name="ck_project_document_revisions_number_positive",
        ),
        sa.CheckConstraint(
            "size_bytes > 0",
            name="ck_project_document_revisions_size_positive",
        ),
        sa.CheckConstraint(
            "length(sha256) = 64",
            name="ck_project_document_revisions_sha256_length",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"], ["project_documents.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("storage_key", name="uq_project_document_revisions_storage_key"),
        sa.UniqueConstraint(
            "document_id", "revision_number",
            name="uq_project_document_revisions_number",
        ),
        sa.UniqueConstraint(
            "document_id", "sha256",
            name="uq_project_document_revisions_sha256",
        ),
    )
    op.create_index(
        "ix_project_document_revisions_document_id",
        "project_document_revisions",
        ["document_id"],
    )

    op.create_table(
        "document_tags",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("normalized_name", sa.String(60), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "project_id", "normalized_name", name="uq_document_tags_project_name"
        ),
    )
    op.create_index("ix_document_tags_project_id", "document_tags", ["project_id"])

    op.create_table(
        "project_document_tags",
        sa.Column("document_id", sa.Uuid(), nullable=False),
        sa.Column("tag_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["document_id"], ["project_documents.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["tag_id"], ["document_tags.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("document_id", "tag_id"),
    )
    op.create_index("ix_project_document_tags_tag_id", "project_document_tags", ["tag_id"])

    now = datetime.now(timezone.utc)
    bind = op.get_bind()
    for sort_order, (key, (name, description)) in enumerate(
        DOCUMENT_CATEGORIES.items(), start=1
    ):
        bind.execute(
            sa.text(
                "INSERT INTO document_categories "
                "(id, key, name, description, sort_order, is_active, created_at, updated_at) "
                "VALUES (:id, :key, :name, :description, :sort_order, :is_active, :now, :now)"
            ),
            {
                "id": _category_id(key),
                "key": key,
                "name": name,
                "description": description,
                "sort_order": sort_order,
                "is_active": True,
                "now": now,
            },
        )


def downgrade() -> None:
    op.drop_table("project_document_tags")
    op.drop_table("document_tags")
    op.drop_table("project_document_revisions")
    op.drop_table("project_documents")
    op.drop_table("project_folders")
    op.drop_table("document_categories")
