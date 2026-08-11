from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, literal, or_, select, union_all
from sqlalchemy.orm import Session

from app.documents.models import (
    DocumentCategory,
    DocumentTag,
    ProjectDocument,
    ProjectDocumentRevision,
    ProjectDocumentTag,
    ProjectFolder,
)


@dataclass(frozen=True)
class CategoryCount:
    category: DocumentCategory
    folder_count: int
    document_count: int


@dataclass(frozen=True)
class ItemReference:
    kind: str
    item_id: UUID


def get_category(session: Session, category_id: UUID) -> DocumentCategory | None:
    return session.scalar(
        select(DocumentCategory).where(
            DocumentCategory.id == category_id,
            DocumentCategory.is_active.is_(True),
        )
    )


def list_category_counts(session: Session, project_id: UUID) -> list[CategoryCount]:
    folder_count = (
        select(func.count(ProjectFolder.id))
        .where(
            ProjectFolder.project_id == project_id,
            ProjectFolder.category_id == DocumentCategory.id,
            ProjectFolder.deleted_at.is_(None),
        )
        .correlate(DocumentCategory)
        .scalar_subquery()
    )
    document_count = (
        select(func.count(ProjectDocument.id))
        .where(
            ProjectDocument.project_id == project_id,
            ProjectDocument.category_id == DocumentCategory.id,
            ProjectDocument.deleted_at.is_(None),
        )
        .correlate(DocumentCategory)
        .scalar_subquery()
    )
    rows = session.execute(
        select(DocumentCategory, folder_count, document_count)
        .where(DocumentCategory.is_active.is_(True))
        .order_by(DocumentCategory.sort_order, DocumentCategory.id)
    ).all()
    return [CategoryCount(category, int(folders), int(documents)) for category, folders, documents in rows]


def get_folder(
    session: Session,
    project_id: UUID,
    folder_id: UUID,
    *,
    include_deleted: bool = False,
    for_update: bool = False,
) -> ProjectFolder | None:
    statement = select(ProjectFolder).where(
        ProjectFolder.project_id == project_id,
        ProjectFolder.id == folder_id,
    )
    if not include_deleted:
        statement = statement.where(ProjectFolder.deleted_at.is_(None))
    if for_update:
        statement = statement.with_for_update(of=ProjectFolder).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def find_active_folder_by_name(
    session: Session,
    *,
    project_id: UUID,
    category_id: UUID,
    parent_id: UUID | None,
    normalized_name: str,
    excluding_id: UUID | None = None,
) -> ProjectFolder | None:
    statement = select(ProjectFolder).where(
        ProjectFolder.project_id == project_id,
        ProjectFolder.category_id == category_id,
        ProjectFolder.normalized_name == normalized_name,
        ProjectFolder.deleted_at.is_(None),
    )
    statement = statement.where(
        ProjectFolder.parent_id.is_(None)
        if parent_id is None
        else ProjectFolder.parent_id == parent_id
    )
    if excluding_id is not None:
        statement = statement.where(ProjectFolder.id != excluding_id)
    return session.scalar(statement.limit(1))


def list_folders(
    session: Session,
    project_id: UUID,
    category_id: UUID,
    parent_id: UUID | None,
    *,
    include_deleted: bool = False,
) -> list[ProjectFolder]:
    statement = select(ProjectFolder).where(
        ProjectFolder.project_id == project_id,
        ProjectFolder.category_id == category_id,
    )
    statement = statement.where(
        ProjectFolder.parent_id.is_(None)
        if parent_id is None
        else ProjectFolder.parent_id == parent_id
    )
    if not include_deleted:
        statement = statement.where(ProjectFolder.deleted_at.is_(None))
    return list(
        session.scalars(
            statement.order_by(ProjectFolder.normalized_name, ProjectFolder.id)
        ).all()
    )


def folder_contains(
    session: Session,
    project_id: UUID,
    folder_id: UUID,
    candidate_parent_id: UUID | None,
) -> bool:
    visited: set[UUID] = set()
    current_id = candidate_parent_id
    while current_id is not None:
        if current_id == folder_id or current_id in visited:
            return True
        visited.add(current_id)
        current = get_folder(session, project_id, current_id)
        if current is None:
            return False
        current_id = current.parent_id
    return False


def list_item_references(
    session: Session,
    *,
    project_id: UUID,
    category_id: UUID,
    folder_id: UUID | None,
    query: str | None,
    item_type: str,
    sort: str,
    include_deleted: bool,
    limit: int,
    offset: int,
) -> tuple[list[ItemReference], int]:
    search = f"%{query.casefold()}%" if query else None
    statements = []
    if item_type in {"all", "folder"}:
        folders = select(
            literal("folder").label("kind"),
            ProjectFolder.id.label("item_id"),
            ProjectFolder.normalized_name.label("sort_name"),
            ProjectFolder.updated_at.label("sort_date"),
        ).where(
            ProjectFolder.project_id == project_id,
            ProjectFolder.category_id == category_id,
            ProjectFolder.parent_id.is_(None) if folder_id is None else ProjectFolder.parent_id == folder_id,
        )
        if not include_deleted:
            folders = folders.where(ProjectFolder.deleted_at.is_(None))
        if search:
            folders = folders.where(ProjectFolder.normalized_name.like(search))
        statements.append(folders)
    if item_type in {"all", "document"}:
        documents = select(
            literal("document").label("kind"),
            ProjectDocument.id.label("item_id"),
            ProjectDocument.normalized_title.label("sort_name"),
            ProjectDocument.updated_at.label("sort_date"),
        ).where(
            ProjectDocument.project_id == project_id,
            ProjectDocument.category_id == category_id,
            ProjectDocument.folder_id.is_(None) if folder_id is None else ProjectDocument.folder_id == folder_id,
        )
        if not include_deleted:
            documents = documents.where(ProjectDocument.deleted_at.is_(None))
        if search:
            revision_match = select(ProjectDocumentRevision.id).where(
                ProjectDocumentRevision.document_id == ProjectDocument.id,
                func.lower(ProjectDocumentRevision.original_filename).like(search),
            ).exists()
            tag_match = (
                select(ProjectDocumentTag.document_id)
                .join(DocumentTag, DocumentTag.id == ProjectDocumentTag.tag_id)
                .where(
                    ProjectDocumentTag.document_id == ProjectDocument.id,
                    ProjectDocumentTag.project_id == project_id,
                    DocumentTag.normalized_name.like(search),
                )
                .exists()
            )
            documents = documents.where(
                or_(
                    ProjectDocument.normalized_title.like(search),
                    func.lower(func.coalesce(ProjectDocument.description, "")).like(search),
                    revision_match,
                    tag_match,
                )
            )
        statements.append(documents)
    combined = union_all(*statements).subquery()
    total = int(session.scalar(select(func.count()).select_from(combined)) or 0)
    primary_order = {
        "name_asc": combined.c.sort_name.asc(),
        "name_desc": combined.c.sort_name.desc(),
        "updated_desc": combined.c.sort_date.desc(),
    }[sort]
    rows = session.execute(
        select(combined.c.kind, combined.c.item_id)
        .order_by(primary_order, combined.c.kind, combined.c.item_id)
        .offset(offset)
        .limit(limit)
    ).all()
    return [ItemReference(kind, item_id) for kind, item_id in rows], total


def get_folders_by_ids(session: Session, project_id: UUID, ids: list[UUID]) -> list[ProjectFolder]:
    if not ids:
        return []
    return list(
        session.scalars(
            select(ProjectFolder).where(
                ProjectFolder.project_id == project_id,
                ProjectFolder.id.in_(ids),
            )
        ).all()
    )


def get_documents_by_ids(session: Session, project_id: UUID, ids: list[UUID]) -> list[ProjectDocument]:
    if not ids:
        return []
    return list(
        session.scalars(
            select(ProjectDocument).where(
                ProjectDocument.project_id == project_id,
                ProjectDocument.id.in_(ids),
            )
        ).all()
    )


def get_document(
    session: Session,
    project_id: UUID,
    document_id: UUID,
    *,
    include_deleted: bool = False,
    for_update: bool = False,
) -> ProjectDocument | None:
    statement = select(ProjectDocument).where(
        ProjectDocument.project_id == project_id,
        ProjectDocument.id == document_id,
    )
    if not include_deleted:
        statement = statement.where(ProjectDocument.deleted_at.is_(None))
    if for_update:
        statement = statement.with_for_update(of=ProjectDocument).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def find_active_document_by_title(
    session: Session,
    *,
    project_id: UUID,
    category_id: UUID,
    folder_id: UUID | None,
    normalized_title: str,
    for_update: bool = False,
) -> ProjectDocument | None:
    statement = select(ProjectDocument).where(
        ProjectDocument.project_id == project_id,
        ProjectDocument.category_id == category_id,
        ProjectDocument.normalized_title == normalized_title,
        ProjectDocument.deleted_at.is_(None),
        ProjectDocument.folder_id.is_(None)
        if folder_id is None
        else ProjectDocument.folder_id == folder_id,
    )
    if for_update:
        statement = statement.with_for_update(of=ProjectDocument).execution_options(
            populate_existing=True
        )
    return session.scalar(statement.limit(1))


def list_revisions(
    session: Session, document_id: UUID
) -> list[ProjectDocumentRevision]:
    return list(
        session.scalars(
            select(ProjectDocumentRevision)
            .where(ProjectDocumentRevision.document_id == document_id)
            .order_by(
                ProjectDocumentRevision.revision_number.desc(),
                ProjectDocumentRevision.id,
            )
        ).all()
    )


def get_revision(
    session: Session, document_id: UUID, revision_id: UUID
) -> ProjectDocumentRevision | None:
    return session.scalar(
        select(ProjectDocumentRevision).where(
            ProjectDocumentRevision.document_id == document_id,
            ProjectDocumentRevision.id == revision_id,
        )
    )


def current_revisions(
    session: Session, document_ids: list[UUID]
) -> dict[UUID, tuple[ProjectDocumentRevision, int]]:
    if not document_ids:
        return {}
    counts = (
        select(
            ProjectDocumentRevision.document_id.label("document_id"),
            func.max(ProjectDocumentRevision.revision_number).label("latest"),
            func.count(ProjectDocumentRevision.id).label("revision_count"),
        )
        .where(ProjectDocumentRevision.document_id.in_(document_ids))
        .group_by(ProjectDocumentRevision.document_id)
        .subquery()
    )
    rows = session.execute(
        select(ProjectDocumentRevision, counts.c.revision_count)
        .join(
            counts,
            (counts.c.document_id == ProjectDocumentRevision.document_id)
            & (counts.c.latest == ProjectDocumentRevision.revision_number),
        )
    ).all()
    return {
        revision.document_id: (revision, int(revision_count))
        for revision, revision_count in rows
    }


def categories_by_ids(session: Session, ids: set[UUID]) -> dict[UUID, DocumentCategory]:
    if not ids:
        return {}
    return {
        category.id: category
        for category in session.scalars(
            select(DocumentCategory).where(DocumentCategory.id.in_(ids))
        ).all()
    }


def tags_by_document(session: Session, document_ids: list[UUID]) -> dict[UUID, list[DocumentTag]]:
    result = {document_id: [] for document_id in document_ids}
    if not document_ids:
        return result
    rows = session.execute(
        select(ProjectDocumentTag.document_id, DocumentTag)
        .join(DocumentTag, DocumentTag.id == ProjectDocumentTag.tag_id)
        .where(ProjectDocumentTag.document_id.in_(document_ids))
        .order_by(DocumentTag.normalized_name, DocumentTag.id)
    ).all()
    for document_id, tag in rows:
        result[document_id].append(tag)
    return result


def project_storage_values(session: Session, project_id: UUID) -> tuple[int, int, int]:
    used = session.scalar(
        select(func.coalesce(func.sum(ProjectDocumentRevision.size_bytes), 0))
        .join(ProjectDocument, ProjectDocument.id == ProjectDocumentRevision.document_id)
        .where(ProjectDocument.project_id == project_id)
    )
    active = session.scalar(
        select(func.count(ProjectDocument.id)).where(
            ProjectDocument.project_id == project_id,
            ProjectDocument.deleted_at.is_(None),
        )
    )
    deleted = session.scalar(
        select(func.count(ProjectDocument.id)).where(
            ProjectDocument.project_id == project_id,
            ProjectDocument.deleted_at.is_not(None),
        )
    )
    return int(used or 0), int(active or 0), int(deleted or 0)


def list_active_project_folders(session: Session, project_id: UUID) -> list[ProjectFolder]:
    return list(
        session.scalars(
            select(ProjectFolder)
            .where(
                ProjectFolder.project_id == project_id,
                ProjectFolder.deleted_at.is_(None),
            )
            .order_by(ProjectFolder.category_id, ProjectFolder.normalized_name, ProjectFolder.id)
        ).all()
    )


def list_active_project_documents(session: Session, project_id: UUID) -> list[ProjectDocument]:
    return list(
        session.scalars(
            select(ProjectDocument)
            .where(
                ProjectDocument.project_id == project_id,
                ProjectDocument.deleted_at.is_(None),
            )
            .order_by(ProjectDocument.category_id, ProjectDocument.normalized_title, ProjectDocument.id)
        ).all()
    )


def list_revisions_for_documents(
    session: Session, document_ids: list[UUID]
) -> dict[UUID, list[ProjectDocumentRevision]]:
    result = {document_id: [] for document_id in document_ids}
    if not document_ids:
        return result
    revisions = session.scalars(
        select(ProjectDocumentRevision)
        .where(ProjectDocumentRevision.document_id.in_(document_ids))
        .order_by(
            ProjectDocumentRevision.document_id,
            ProjectDocumentRevision.revision_number.desc(),
            ProjectDocumentRevision.id,
        )
    ).all()
    for revision in revisions:
        result[revision.document_id].append(revision)
    return result


def lock_folders(
    session: Session,
    project_id: UUID,
    ids: set[UUID],
    *,
    include_deleted: bool,
) -> list[ProjectFolder]:
    if not ids:
        return []
    statement = select(ProjectFolder).where(
        ProjectFolder.project_id == project_id,
        ProjectFolder.id.in_(ids),
    )
    if not include_deleted:
        statement = statement.where(ProjectFolder.deleted_at.is_(None))
    return list(
        session.scalars(
            statement.order_by(ProjectFolder.id).with_for_update(of=ProjectFolder)
        ).all()
    )


def lock_documents(
    session: Session,
    project_id: UUID,
    ids: set[UUID],
    *,
    include_deleted: bool,
) -> list[ProjectDocument]:
    if not ids:
        return []
    statement = select(ProjectDocument).where(
        ProjectDocument.project_id == project_id,
        ProjectDocument.id.in_(ids),
    )
    if not include_deleted:
        statement = statement.where(ProjectDocument.deleted_at.is_(None))
    return list(
        session.scalars(
            statement.order_by(ProjectDocument.id).with_for_update(of=ProjectDocument)
        ).all()
    )


def list_project_folders(
    session: Session, project_id: UUID, *, include_deleted: bool
) -> list[ProjectFolder]:
    statement = select(ProjectFolder).where(ProjectFolder.project_id == project_id)
    if not include_deleted:
        statement = statement.where(ProjectFolder.deleted_at.is_(None))
    return list(session.scalars(statement.order_by(ProjectFolder.id)).all())


def list_project_documents(
    session: Session, project_id: UUID, *, include_deleted: bool
) -> list[ProjectDocument]:
    statement = select(ProjectDocument).where(ProjectDocument.project_id == project_id)
    if not include_deleted:
        statement = statement.where(ProjectDocument.deleted_at.is_(None))
    return list(session.scalars(statement.order_by(ProjectDocument.id)).all())


def list_project_revisions(
    session: Session, project_id: UUID
) -> list[ProjectDocumentRevision]:
    return list(
        session.scalars(
            select(ProjectDocumentRevision)
            .join(ProjectDocument, ProjectDocument.id == ProjectDocumentRevision.document_id)
            .where(ProjectDocument.project_id == project_id)
            .order_by(ProjectDocumentRevision.id)
        ).all()
    )


def existing_revision_storage_keys(
    session: Session, storage_keys: set[str]
) -> set[str]:
    existing: set[str] = set()
    ordered = sorted(storage_keys)
    for offset in range(0, len(ordered), 500):
        existing.update(
            session.scalars(
                select(ProjectDocumentRevision.storage_key).where(
                    ProjectDocumentRevision.storage_key.in_(ordered[offset : offset + 500])
                )
            ).all()
        )
    return existing


def tags_by_normalized_names(
    session: Session, project_id: UUID, names: set[str]
) -> dict[str, DocumentTag]:
    if not names:
        return {}
    return {
        tag.normalized_name: tag
        for tag in session.scalars(
            select(DocumentTag).where(
                DocumentTag.project_id == project_id,
                DocumentTag.normalized_name.in_(names),
            )
        ).all()
    }


def document_tag_links(session: Session, document_id: UUID) -> list[ProjectDocumentTag]:
    return list(
        session.scalars(
            select(ProjectDocumentTag).where(
                ProjectDocumentTag.document_id == document_id
            )
        ).all()
    )
