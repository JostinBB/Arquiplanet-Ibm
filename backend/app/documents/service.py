from __future__ import annotations

from pathlib import Path, PurePath, PurePosixPath
import tempfile
from typing import BinaryIO
from urllib.parse import quote
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit_event
from app.core.errors import DomainError
from app.documents import repository
from app.documents.archive import ArchiveEntry, PreparedArchive, build_archive
from app.documents.models import DocumentCategory, ProjectDocument, ProjectFolder
from app.documents.models import ProjectDocumentRevision
from app.documents.security import DocumentNameError, detected_preview_kind, validate_document_name
from app.documents.storage import (
    DocumentStorage,
    InvalidStorageKey,
    StorageLimitExceeded,
    object_storage_key,
)
from app.core.config import get_settings
from app.documents.schemas import (
    DocumentCategoryRead,
    DocumentArchiveSelection,
    DocumentItemPage,
    DocumentItemRead,
    DocumentUploadRead,
    DocumentRevisionRead,
    DocumentTagRead,
    ProjectDocumentRead,
    ProjectFolderCreate,
    ProjectFolderRead,
    ProjectFolderUpdate,
    ProjectStorageSummary,
    folder_name_key,
    document_title_key,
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


def require_document(
    session: Session,
    project_id: UUID,
    document_id: UUID,
    *,
    include_deleted: bool = False,
    for_update: bool = False,
) -> ProjectDocument:
    document = repository.get_document(
        session,
        project_id,
        document_id,
        include_deleted=include_deleted,
        for_update=for_update,
    )
    if document is None:
        raise DomainError("DOCUMENT_NOT_FOUND", "Archivo no encontrado.", status_code=404)
    return document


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


def document_read(session: Session, document: ProjectDocument) -> ProjectDocumentRead:
    revisions = repository.current_revisions(session, [document.id])
    if document.id not in revisions:
        raise DomainError(
            "DOCUMENT_OBJECT_MISSING",
            "El archivo físico no está disponible; revisa el almacenamiento.",
            status_code=409,
        )
    revision, count = revisions[document.id]
    category = repository.get_category(session, document.category_id)
    tags = repository.tags_by_document(session, [document.id])[document.id]
    return _document_read(document, category, revision, count, tags)


def get_document_detail(
    session: Session, project_id: UUID, document_id: UUID
) -> ProjectDocumentRead:
    require_document_project(session, project_id, mutation=False)
    return document_read(session, require_document(session, project_id, document_id))


def revision_read(revision: ProjectDocumentRevision, *, sample: bytes | None = None) -> DocumentRevisionRead:
    preview_kind = (
        detected_preview_kind(revision.original_filename, revision.media_type, sample)
        if sample is not None
        else _preview_candidate(revision.safe_extension)
    )
    return DocumentRevisionRead(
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
        preview_kind=preview_kind,
    )


def list_document_revisions(
    session: Session, project_id: UUID, document_id: UUID
) -> list[DocumentRevisionRead]:
    require_document_project(session, project_id, mutation=False)
    document = require_document(session, project_id, document_id)
    return [revision_read(revision) for revision in repository.list_revisions(session, document.id)]


def _storage_summary(session: Session, project_id: UUID) -> ProjectStorageSummary:
    used, active, deleted = repository.project_storage_values(session, project_id)
    return ProjectStorageSummary(
        used_bytes=used,
        document_count=active,
        deleted_count=deleted,
    )


def _discard_committed(storage: DocumentStorage, storage_key: str) -> None:
    try:
        if storage.exists(storage_key):
            batch = storage.quarantine([storage_key], UUID(int=0))
            storage.purge(batch)
    except (FileNotFoundError, InvalidStorageKey):
        return


def upload_document(
    session: Session,
    storage: DocumentStorage,
    project_id: UUID,
    *,
    stream: BinaryIO,
    filename: str,
    media_type: str | None,
    category_id: UUID | None,
    folder_id: UUID | None,
    title: str | None,
    note: str | None,
    correlation_id: UUID,
    document_id: UUID | None = None,
) -> DocumentUploadRead:
    try:
        safe_filename = validate_document_name(filename)
    except DocumentNameError as exc:
        raise DomainError(
            "DOCUMENT_FILE_TYPE_BLOCKED",
            "Este tipo de archivo está bloqueado por seguridad.",
            status_code=415,
            field="file",
        ) from exc
    sample = stream.read(1024 * 1024)
    stream.seek(0)
    try:
        staged = storage.stage(stream, max_bytes=get_settings().document_max_file_bytes)
    except StorageLimitExceeded as exc:
        raise DomainError(
            "DOCUMENT_FILE_TOO_LARGE",
            "El archivo supera el límite de 2 GB.",
            status_code=413,
            field="file",
        ) from exc
    if staged.size_bytes == 0:
        storage.discard_staged(staged.staging_key)
        raise DomainError(
            "DOCUMENT_FILE_EMPTY", "El archivo está vacío.", field="file"
        )
    committed_key: str | None = None
    try:
        require_document_project(session, project_id, mutation=True, for_update=True)
        is_new_document = False
        if document_id is None:
            if category_id is None:
                raise DomainError(
                    "DOCUMENT_CATEGORY_NOT_FOUND",
                    "Categoría de archivo no encontrada.",
                    status_code=404,
                    field="category_id",
                )
            require_category(session, category_id)
            if folder_id is not None:
                folder = require_folder(session, project_id, folder_id)
                if folder.category_id != category_id:
                    raise DomainError(
                        "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
                    )
            logical_title = validate_document_name(title or safe_filename)
            document = repository.find_active_document_by_title(
                session,
                project_id=project_id,
                category_id=category_id,
                folder_id=folder_id,
                normalized_title=document_title_key(logical_title),
                for_update=True,
            )
            if document is None:
                document = ProjectDocument(
                    project_id=project_id,
                    category_id=category_id,
                    folder_id=folder_id,
                    title=logical_title,
                    normalized_title=document_title_key(logical_title),
                )
                session.add(document)
                session.flush()
                is_new_document = True
        else:
            document = require_document(
                session, project_id, document_id, for_update=True
            )
        existing = repository.list_revisions(session, document.id)
        if existing and existing[0].sha256 == staged.sha256 and existing[0].size_bytes == staged.size_bytes:
            storage.discard_staged(staged.staging_key)
            result = DocumentUploadRead(
                document=document_read(session, document),
                revision=revision_read(existing[0]),
                is_new_document=False,
                created_revision=False,
                storage=_storage_summary(session, project_id),
            )
            session.commit()
            return result
        revision = ProjectDocumentRevision(
            document_id=document.id,
            revision_number=(existing[0].revision_number + 1) if existing else 1,
            original_filename=safe_filename,
            safe_extension=PurePath(safe_filename).suffix.casefold(),
            media_type=media_type or "application/octet-stream",
            storage_key="pending",
            size_bytes=staged.size_bytes,
            sha256=staged.sha256,
            note=note.strip() if note and note.strip() else None,
        )
        session.add(revision)
        session.flush()
        revision.storage_key = object_storage_key(project_id, document.id, revision.id)
        committed_key = revision.storage_key
        storage.commit(staged, committed_key)
        write_audit_event(
            session,
            entity_type="project_document_revision",
            entity_id=revision.id,
            action="upload",
            before=None,
            after={
                "document_id": str(document.id),
                "revision_number": revision.revision_number,
                "original_filename": revision.original_filename,
                "size_bytes": revision.size_bytes,
                "sha256": revision.sha256,
            },
            correlation_id=correlation_id,
        )
        session.commit()
        return DocumentUploadRead(
            document=document_read(session, document),
            revision=revision_read(revision, sample=sample),
            is_new_document=is_new_document,
            created_revision=True,
            storage=_storage_summary(session, project_id),
        )
    except IntegrityError as exc:
        session.rollback()
        storage.discard_staged(staged.staging_key)
        if committed_key is not None:
            _discard_committed(storage, committed_key)
        raise DomainError(
            "DOCUMENT_REVISION_DUPLICATE",
            "Este contenido ya existe en el historial del archivo.",
            status_code=409,
            field="file",
        ) from exc
    except DocumentNameError as exc:
        session.rollback()
        storage.discard_staged(staged.staging_key)
        raise DomainError(
            "DOCUMENT_FILE_TYPE_BLOCKED",
            "Este tipo de archivo está bloqueado por seguridad.",
            status_code=415,
            field="file",
        ) from exc
    except Exception:
        session.rollback()
        storage.discard_staged(staged.staging_key)
        if committed_key is not None:
            _discard_committed(storage, committed_key)
        raise


def resolve_revision(
    session: Session,
    project_id: UUID,
    document_id: UUID,
    revision_id: UUID | None,
) -> ProjectDocumentRevision:
    require_document_project(session, project_id, mutation=False)
    document = require_document(session, project_id, document_id)
    if revision_id is None:
        revisions = repository.list_revisions(session, document.id)
        revision = revisions[0] if revisions else None
    else:
        revision = repository.get_revision(session, document.id, revision_id)
    if revision is None:
        raise DomainError(
            "DOCUMENT_REVISION_NOT_FOUND", "Revisión no encontrada.", status_code=404
        )
    return revision


def content_disposition(filename: str, *, inline: bool) -> str:
    ascii_name = filename.encode("ascii", "ignore").decode() or "archivo"
    ascii_name = ascii_name.replace('"', "'")
    disposition = "inline" if inline else "attachment"
    return f"{disposition}; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(filename)}"


def _folder_archive_path(folder: ProjectFolder, folders: dict[UUID, ProjectFolder]) -> list[str]:
    result: list[str] = []
    visited: set[UUID] = set()
    current: ProjectFolder | None = folder
    while current is not None:
        if current.id in visited:
            raise DomainError(
                "DOCUMENT_FOLDER_CYCLE",
                "La estructura de carpetas contiene un ciclo.",
                status_code=409,
            )
        visited.add(current.id)
        result.append(current.name)
        current = folders.get(current.parent_id) if current.parent_id else None
    return list(reversed(result))


def _archive_selection_documents(
    session: Session,
    project_id: UUID,
    selection: DocumentArchiveSelection | None,
) -> tuple[Project, list[ProjectDocument], dict[UUID, ProjectFolder]]:
    project = require_document_project(session, project_id, mutation=False)
    folders = repository.list_active_project_folders(session, project_id)
    folder_map = {folder.id: folder for folder in folders}
    documents = repository.list_active_project_documents(session, project_id)
    if selection is None:
        selected = documents
    else:
        explicit_document_ids = set(selection.document_ids)
        requested_folder_ids = set(selection.folder_ids)
        if not explicit_document_ids and not requested_folder_ids:
            raise DomainError(
                "DOCUMENT_ARCHIVE_EMPTY",
                "Selecciona al menos un archivo o carpeta.",
            )
        if len(repository.get_documents_by_ids(session, project_id, list(explicit_document_ids))) != len(explicit_document_ids):
            raise DomainError("DOCUMENT_NOT_FOUND", "Archivo no encontrado.", status_code=404)
        requested_folders = repository.get_folders_by_ids(
            session, project_id, list(requested_folder_ids)
        )
        if len(requested_folders) != len(requested_folder_ids) or any(
            folder.deleted_at is not None for folder in requested_folders
        ):
            raise DomainError(
                "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
            )
        expanded = set(requested_folder_ids)
        changed = True
        while changed:
            before = len(expanded)
            expanded.update(
                folder.id for folder in folders if folder.parent_id in expanded
            )
            changed = len(expanded) != before
        selected = [
            document
            for document in documents
            if document.id in explicit_document_ids or document.folder_id in expanded
        ]
    if not selected:
        raise DomainError(
            "DOCUMENT_ARCHIVE_EMPTY",
            "No hay archivos disponibles para exportar.",
        )
    if len(selected) > get_settings().document_zip_max_selection:
        raise DomainError(
            "DOCUMENT_ARCHIVE_TOO_LARGE",
            "La selección supera el máximo de 2.000 archivos.",
            status_code=413,
        )
    return project, selected, folder_map


def prepare_document_archive(
    session: Session,
    storage: DocumentStorage,
    project_id: UUID,
    *,
    selection: DocumentArchiveSelection | None,
    include_history: bool,
) -> PreparedArchive:
    project, documents, folders = _archive_selection_documents(
        session, project_id, selection
    )
    document_ids = [document.id for document in documents]
    revisions_by_document = repository.list_revisions_for_documents(
        session, document_ids
    )
    categories = repository.categories_by_ids(
        session, {document.category_id for document in documents}
    )
    entries: list[ArchiveEntry] = []
    manifest_files: list[dict[str, object]] = []
    for document in documents:
        revisions = revisions_by_document.get(document.id, [])
        if not revisions:
            raise DomainError(
                "DOCUMENT_OBJECT_MISSING",
                "El archivo no tiene una revisión descargable.",
                status_code=409,
            )
        category = categories[document.category_id]
        components = [category.name]
        if document.folder_id is not None:
            folder = folders.get(document.folder_id)
            if folder is None:
                raise DomainError(
                    "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
                )
            components.extend(_folder_archive_path(folder, folders))
        current = revisions[0]
        selected_revisions = revisions if include_history else [current]
        for revision in selected_revisions:
            if not storage.exists(revision.storage_key):
                raise DomainError(
                    "DOCUMENT_OBJECT_MISSING",
                    "Un archivo físico no está disponible; no se generó un ZIP parcial.",
                    status_code=409,
                )
            if revision.id == current.id:
                logical_path = str(PurePosixPath(*components, document.title))
            else:
                logical_path = str(
                    PurePosixPath(
                        *components,
                        "_historial",
                        document.title,
                        f"revision-{revision.revision_number:04d}",
                        revision.original_filename,
                    )
                )
            entries.append(
                ArchiveEntry(
                    revision.id,
                    revision.storage_key,
                    logical_path,
                    revision.size_bytes,
                    revision.sha256,
                )
            )
            manifest_files.append(
                {
                    "document_id": str(document.id),
                    "document_title": document.title,
                    "revision_id": str(revision.id),
                    "revision_number": revision.revision_number,
                    "original_filename": revision.original_filename,
                    "sha256": revision.sha256,
                    "size_bytes": revision.size_bytes,
                    "archive_path": logical_path,
                }
            )
    manifest: dict[str, object] = {
        "format": "arquiplanet-project-archive-v1",
        "project": {"id": str(project.id), "name": project.name},
        "includes_history": include_history,
        "files": manifest_files,
    }
    safe_project_name = "-".join(project.name.strip().split()) or "obra"
    return build_archive(
        storage,
        entries,
        manifest,
        Path(tempfile.gettempdir()) / "arquiplanet-document-exports",
        download_name=f"{safe_project_name}-archivos.zip",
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
