from __future__ import annotations

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import Base, TimestampMixin, VersionMixin, utcnow


class DocumentCategory(Base, TimestampMixin):
    __tablename__ = "document_categories"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    key: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    description: Mapped[str] = mapped_column(String(255))
    sort_order: Mapped[int] = mapped_column(Integer, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class ProjectFolder(Base, TimestampMixin, VersionMixin):
    __tablename__ = "project_folders"
    __table_args__ = (
        UniqueConstraint(
            "id", "project_id", "category_id",
            name="uq_project_folders_id_project_category",
        ),
        ForeignKeyConstraint(
            ["parent_id", "project_id", "category_id"],
            ["project_folders.id", "project_folders.project_id", "project_folders.category_id"],
            name="fk_project_folders_parent_scope",
            ondelete="RESTRICT",
            use_alter=True,
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint(
            "(deleted_at IS NULL AND purge_after IS NULL) OR "
            "(deleted_at IS NOT NULL AND purge_after IS NOT NULL)",
            name="ck_project_folders_trash_dates",
        ),
        Index(
            "uq_project_folders_active_root_name",
            "project_id", "category_id", "normalized_name",
            unique=True,
            postgresql_where=text("parent_id IS NULL AND deleted_at IS NULL"),
            sqlite_where=text("parent_id IS NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_project_folders_active_nested_name",
            "project_id", "category_id", "parent_id", "normalized_name",
            unique=True,
            postgresql_where=text("parent_id IS NOT NULL AND deleted_at IS NULL"),
            sqlite_where=text("parent_id IS NOT NULL AND deleted_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_categories.id", ondelete="RESTRICT"), index=True
    )
    parent_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    name: Mapped[str] = mapped_column(String(255))
    normalized_name: Mapped[str] = mapped_column(String(255))
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    purge_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class ProjectDocument(Base, TimestampMixin, VersionMixin):
    __tablename__ = "project_documents"
    __table_args__ = (
        UniqueConstraint("id", "project_id", name="uq_project_documents_id_project"),
        ForeignKeyConstraint(
            ["folder_id", "project_id", "category_id"],
            ["project_folders.id", "project_folders.project_id", "project_folders.category_id"],
            name="fk_project_documents_folder_scope",
            ondelete="RESTRICT",
            deferrable=True,
            initially="DEFERRED",
        ),
        CheckConstraint(
            "(deleted_at IS NULL AND purge_after IS NULL) OR "
            "(deleted_at IS NOT NULL AND purge_after IS NOT NULL)",
            name="ck_project_documents_trash_dates",
        ),
        Index(
            "uq_project_documents_active_root_title",
            "project_id", "category_id", "normalized_title",
            unique=True,
            postgresql_where=text("folder_id IS NULL AND deleted_at IS NULL"),
            sqlite_where=text("folder_id IS NULL AND deleted_at IS NULL"),
        ),
        Index(
            "uq_project_documents_active_nested_title",
            "project_id", "category_id", "folder_id", "normalized_title",
            unique=True,
            postgresql_where=text("folder_id IS NOT NULL AND deleted_at IS NULL"),
            sqlite_where=text("folder_id IS NOT NULL AND deleted_at IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    category_id: Mapped[UUID] = mapped_column(
        ForeignKey("document_categories.id", ondelete="RESTRICT"), index=True
    )
    folder_id: Mapped[UUID | None] = mapped_column(Uuid, index=True)
    title: Mapped[str] = mapped_column(String(255))
    normalized_title: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    purge_after: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)


class ProjectDocumentRevision(Base):
    __tablename__ = "project_document_revisions"
    __table_args__ = (
        UniqueConstraint(
            "document_id", "revision_number",
            name="uq_project_document_revisions_number",
        ),
        UniqueConstraint(
            "document_id", "sha256",
            name="uq_project_document_revisions_sha256",
        ),
        CheckConstraint("revision_number > 0", name="ck_project_document_revisions_number_positive"),
        CheckConstraint("size_bytes > 0", name="ck_project_document_revisions_size_positive"),
        CheckConstraint("length(sha256) = 64", name="ck_project_document_revisions_sha256_length"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("project_documents.id", ondelete="CASCADE"), index=True
    )
    revision_number: Mapped[int] = mapped_column(Integer)
    original_filename: Mapped[str] = mapped_column(String(255))
    safe_extension: Mapped[str] = mapped_column(String(20))
    media_type: Mapped[str] = mapped_column(String(150), default="application/octet-stream")
    storage_key: Mapped[str] = mapped_column(String(500), unique=True)
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    note: Mapped[str | None] = mapped_column(String(500))
    uploaded_by: Mapped[str] = mapped_column(String(120), default="local-admin")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DocumentTag(Base):
    __tablename__ = "document_tags"
    __table_args__ = (
        UniqueConstraint("project_id", "normalized_name", name="uq_document_tags_project_name"),
        UniqueConstraint("id", "project_id", name="uq_document_tags_id_project"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(60))
    normalized_name: Mapped[str] = mapped_column(String(60))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ProjectDocumentTag(Base):
    __tablename__ = "project_document_tags"
    __table_args__ = (
        ForeignKeyConstraint(
            ["document_id", "project_id"],
            ["project_documents.id", "project_documents.project_id"],
            name="fk_project_document_tags_document_scope",
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["tag_id", "project_id"],
            ["document_tags.id", "document_tags.project_id"],
            name="fk_project_document_tags_tag_scope",
            ondelete="CASCADE",
        ),
    )

    document_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    tag_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    project_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
