from __future__ import annotations

from pathlib import PurePath
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit_event
from app.core.errors import DomainError
from app.documents import repository
from app.documents.models import DocumentCategory, ProjectDocument, ProjectFolder
from app.documents.schemas import (
    DocumentCategoryRead,
    DocumentItemPage,
    DocumentItemRead,
    DocumentRevisionRead,
    DocumentTagRead,
    ProjectDocumentRead,
    ProjectFolderCreate,
    ProjectFolderRead,
    ProjectFolderUpdate,
    ProjectStorageSummary,
    folder_name_key,
)
from app.projects import repository as project_repository
from app.projects.models import Project


def require_document_project(
    session: Session,
    project_id: UUID,
    *,
    mutation: bool,
    for_update: bool = False,
) -> Project:
    project = project_repository.get_project(
        session,
        project_id,
        include_archived=True,
        for_update=for_update,
    )
    if project is None:
        raise DomainError("PROJECT_NOT_FOUND", "Proyecto no encontrado.", status_code=404)
    if mutation and project.archived_at is not None:
        raise DomainError(
            "PROJECT_ARCHIVED_READ_ONLY",
            "Esta obra está archivada; puedes consultar y descargar sus archivos, pero no modificarlos.",
            status_code=409,
        )
    return project


def require_category(session: Session, category_id: UUID) -> DocumentCategory:
    category = repository.get_category(session, category_id)
    if category is None:
        raise DomainError(
            "DOCUMENT_CATEGORY_NOT_FOUND",
            "Categoría de archivo no encontrada.",
            status_code=404,
            field="category_id",
        )
    return category


def require_folder(
    session: Session,
    project_id: UUID,
    folder_id: UUID,
    *,
    include_deleted: bool = False,
    for_update: bool = False,
) -> ProjectFolder:
    folder = repository.get_folder(
        session,
        project_id,
        folder_id,
        include_deleted=include_deleted,
        for_update=for_update,
    )
    if folder is None:
        raise DomainError(
            "DOCUMENT_FOLDER_NOT_FOUND",
            "Carpeta no encontrada.",
            status_code=404,
        )
    return folder


def _folder_snapshot(folder: ProjectFolder) -> dict[str, object]:
    return ProjectFolderRead.model_validate(folder).model_dump(mode="json")


def list_categories(session: Session, project_id: UUID) -> list[DocumentCategoryRead]:
    require_document_project(session, project_id, mutation=False)
    return [
        DocumentCategoryRead(
            id=row.category.id,
            key=row.category.key,
            name=row.category.name,
            description=row.category.description,
            sort_order=row.category.sort_order,
            folder_count=row.folder_count,
            document_count=row.document_count,
        )
        for row in repository.list_category_counts(session, project_id)
    ]


def list_folders(
    session: Session,
    project_id: UUID,
    category_id: UUID,
    parent_id: UUID | None,
    *,
    include_deleted: bool,
) -> list[ProjectFolder]:
    require_document_project(session, project_id, mutation=False)
    require_category(session, category_id)
    if parent_id is not None:
        parent = require_folder(
            session, project_id, parent_id, include_deleted=include_deleted
        )
        if parent.category_id != category_id:
            raise DomainError(
                "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
            )
    return repository.list_folders(
        session,
        project_id,
        category_id,
        parent_id,
        include_deleted=include_deleted,
    )


def create_folder(
    session: Session,
    project_id: UUID,
    data: ProjectFolderCreate,
    correlation_id: UUID,
) -> ProjectFolder:
    try:
        require_document_project(
            session, project_id, mutation=True, for_update=True
        )
        require_category(session, data.category_id)
        if data.parent_id is not None:
            parent = require_folder(session, project_id, data.parent_id)
            if parent.category_id != data.category_id:
                raise DomainError(
                    "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
                )
        normalized = folder_name_key(data.name)
        if repository.find_active_folder_by_name(
            session,
            project_id=project_id,
            category_id=data.category_id,
            parent_id=data.parent_id,
            normalized_name=normalized,
        ):
            raise DomainError(
                "DOCUMENT_FOLDER_NAME_EXISTS",
                "Ya existe una carpeta con este nombre.",
                status_code=409,
                field="name",
            )
        folder = ProjectFolder(
            project_id=project_id,
            category_id=data.category_id,
            parent_id=data.parent_id,
            name=data.name,
            normalized_name=normalized,
        )
        session.add(folder)
        session.flush()
        write_audit_event(
            session,
            entity_type="project_folder",
            entity_id=folder.id,
            action="create",
            before=None,
            after=_folder_snapshot(folder),
            correlation_id=correlation_id,
        )
        session.commit()
        return folder
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "DOCUMENT_FOLDER_NAME_EXISTS",
            "Ya existe una carpeta con este nombre.",
            status_code=409,
            field="name",
        ) from exc
    except Exception:
        session.rollback()
        raise


def update_folder(
    session: Session,
    project_id: UUID,
    folder_id: UUID,
    data: ProjectFolderUpdate,
    correlation_id: UUID,
) -> ProjectFolder:
    try:
        require_document_project(
            session, project_id, mutation=True, for_update=True
        )
        folder = require_folder(session, project_id, folder_id, for_update=True)
        if folder.row_version != data.row_version:
            raise DomainError(
                "DOCUMENT_VERSION_CONFLICT",
                "Otra operación actualizó esta carpeta; revisa los datos nuevos.",
                status_code=409,
                field="row_version",
            )
        before = _folder_snapshot(folder)
        updates = data.model_dump(exclude_unset=True, exclude={"row_version"})
        next_parent_id = updates.get("parent_id", folder.parent_id)
        if next_parent_id == folder.id or repository.folder_contains(
            session, project_id, folder.id, next_parent_id
        ):
            raise DomainError(
                "DOCUMENT_FOLDER_CYCLE",
                "Una carpeta no puede moverse dentro de sí misma.",
                status_code=409,
                field="parent_id",
            )
        if next_parent_id is not None:
            parent = require_folder(session, project_id, next_parent_id)
            if parent.category_id != folder.category_id:
                raise DomainError(
                    "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
                )
        next_name = updates.get("name", folder.name)
        normalized = folder_name_key(next_name)
        if repository.find_active_folder_by_name(
            session,
            project_id=project_id,
            category_id=folder.category_id,
            parent_id=next_parent_id,
            normalized_name=normalized,
            excluding_id=folder.id,
        ):
            raise DomainError(
                "DOCUMENT_FOLDER_NAME_EXISTS",
                "Ya existe una carpeta con este nombre.",
                status_code=409,
                field="name",
            )
        folder.name = next_name
        folder.normalized_name = normalized
        folder.parent_id = next_parent_id
        folder.row_version += 1
        session.flush()
        write_audit_event(
            session,
            entity_type="project_folder",
            entity_id=folder.id,
            action="update",
            before=before,
            after=_folder_snapshot(folder),
            correlation_id=correlation_id,
        )
        session.commit()
        return folder
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "DOCUMENT_FOLDER_NAME_EXISTS",
            "Ya existe una carpeta con este nombre.",
            status_code=409,
            field="name",
        ) from exc
    except Exception:
        session.rollback()
        raise


def _preview_candidate(extension: str) -> str | None:
    value = extension.casefold()
    if value == ".pdf":
        return "pdf"
    if value in {".png", ".jpg", ".jpeg", ".webp", ".gif"}:
        return "image"
    if value in {".txt", ".md", ".csv", ".json", ".xml", ".log"}:
        return "text"
    return None


def _document_read(
    document: ProjectDocument,
    category: DocumentCategory,
    revision,
    revision_count: int,
    tags,
) -> ProjectDocumentRead:
    revision_read = DocumentRevisionRead(
        id=revision.id,
        revision_number=revision.revision_number,
        original_filename=revision.original_filename,
        safe_extension=revision.safe_extension,
        media_type=revision.media_type,
        size_bytes=revision.size_bytes,
        sha256=revision.sha256,
        note=revision.note,
        uploaded_by=revision.uploaded_by,
        created_at=revision.created_at,
        preview_kind=_preview_candidate(revision.safe_extension),
    )
    category_read = DocumentCategoryRead(
        id=category.id,
        key=category.key,
        name=category.name,
        description=category.description,
        sort_order=category.sort_order,
        folder_count=0,
        document_count=0,
    )
    return ProjectDocumentRead(
        id=document.id,
        project_id=document.project_id,
        category_id=document.category_id,
        folder_id=document.folder_id,
        title=document.title,
        description=document.description,
        deleted_at=document.deleted_at,
        purge_after=document.purge_after,
        row_version=document.row_version,
        created_at=document.created_at,
        updated_at=document.updated_at,
        category=category_read,
        current_revision=revision_read,
        revision_count=revision_count,
        tags=[DocumentTagRead.model_validate(tag) for tag in tags],
    )


def list_items(
    session: Session,
    project_id: UUID,
    *,
    category_id: UUID,
    folder_id: UUID | None,
    query: str | None,
    item_type: str,
    sort: str,
    include_deleted: bool,
    limit: int,
    offset: int,
) -> DocumentItemPage:
    require_document_project(session, project_id, mutation=False)
    require_category(session, category_id)
    if folder_id is not None:
        folder = require_folder(
            session, project_id, folder_id, include_deleted=include_deleted
        )
        if folder.category_id != category_id:
            raise DomainError(
                "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
            )
    references, total = repository.list_item_references(
        session,
        project_id=project_id,
        category_id=category_id,
        folder_id=folder_id,
        query=query.strip() if query and query.strip() else None,
        item_type=item_type,
        sort=sort,
        include_deleted=include_deleted,
        limit=limit,
        offset=offset,
    )
    folder_ids = [item.item_id for item in references if item.kind == "folder"]
    document_ids = [item.item_id for item in references if item.kind == "document"]
    folders = {
        folder.id: folder
        for folder in repository.get_folders_by_ids(session, project_id, folder_ids)
    }
    documents = {
        document.id: document
        for document in repository.get_documents_by_ids(session, project_id, document_ids)
    }
    revisions = repository.current_revisions(session, document_ids)
    categories = repository.categories_by_ids(
        session, {document.category_id for document in documents.values()}
    )
    tags = repository.tags_by_document(session, document_ids)
    items: list[DocumentItemRead] = []
    for reference in references:
        if reference.kind == "folder":
            folder = folders[reference.item_id]
            items.append(
                DocumentItemRead(
                    kind="folder",
                    folder=ProjectFolderRead.model_validate(folder),
                )
            )
            continue
        document = documents[reference.item_id]
        revision, revision_count = revisions[document.id]
        items.append(
            DocumentItemRead(
                kind="document",
                document=_document_read(
                    document,
                    categories[document.category_id],
                    revision,
                    revision_count,
                    tags[document.id],
                ),
            )
        )
    used, active, deleted = repository.project_storage_values(session, project_id)
    return DocumentItemPage(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
        storage=ProjectStorageSummary(
            used_bytes=used,
            document_count=active,
            deleted_count=deleted,
        ),
    )
