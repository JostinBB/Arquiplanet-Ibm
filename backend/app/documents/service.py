from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePath, PurePosixPath
import tempfile
from typing import BinaryIO
import unicodedata
from urllib.parse import quote
from uuid import UUID, uuid4

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit_event
from app.core.errors import DomainError
from app.documents import lifecycle as document_lifecycle, repository
from app.documents.archive import ArchiveEntry, PreparedArchive, build_archive
from app.documents.models import (
    DocumentCategory,
    DocumentTag,
    ProjectDocument,
    ProjectDocumentTag,
    ProjectFolder,
)
from app.documents.models import ProjectDocumentRevision
from app.documents.security import DocumentNameError, detected_preview_kind, validate_document_name
from app.documents.storage import (
    DocumentStorage,
    InvalidStorageKey,
    QuarantineBatch,
    StorageLimitExceeded,
    object_storage_key,
)
from app.core.config import get_settings
from app.documents.schemas import (
    DocumentCategoryRead,
    DocumentArchiveSelection,
    DocumentBulkMove,
    DocumentBulkSelection,
    DocumentItemPage,
    DocumentItemRead,
    DocumentUploadRead,
    DocumentRevisionRead,
    DocumentTagRead,
    DocumentMutationRead,
    DocumentTrashItemRead,
    DocumentTrashPage,
    ProjectDocumentRead,
    ProjectDocumentUpdate,
    ProjectFolderCreate,
    ProjectFolderRead,
    ProjectFolderUpdate,
    ProjectStorageSummary,
    folder_name_key,
    document_title_key,
    normalize_tag_name,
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


def _require_upload_target(
    session: Session,
    project_id: UUID,
    *,
    category_id: UUID | None,
    folder_id: UUID | None,
    document_id: UUID | None,
    for_update: bool,
) -> ProjectDocument | None:
    require_document_project(
        session,
        project_id,
        mutation=True,
        for_update=for_update,
    )
    if document_id is not None:
        return require_document(
            session,
            project_id,
            document_id,
            for_update=for_update,
        )
    if category_id is None:
        raise DomainError(
            "DOCUMENT_CATEGORY_NOT_FOUND",
            "Categoría de archivo no encontrada.",
            status_code=404,
            field="category_id",
        )
    require_category(session, category_id)
    if folder_id is not None:
        folder = require_folder(
            session,
            project_id,
            folder_id,
            for_update=for_update,
        )
        if folder.category_id != category_id:
            raise DomainError(
                "DOCUMENT_FOLDER_NOT_FOUND",
                "Carpeta no encontrada.",
                status_code=404,
            )
    return None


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
    _require_upload_target(
        session,
        project_id,
        category_id=category_id,
        folder_id=folder_id,
        document_id=document_id,
        for_update=False,
    )
    session.rollback()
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
        existing_document = _require_upload_target(
            session,
            project_id,
            category_id=category_id,
            folder_id=folder_id,
            document_id=document_id,
            for_update=True,
        )
        is_new_document = False
        if document_id is None:
            assert category_id is not None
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
            assert existing_document is not None
            document = existing_document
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
        revision_id = uuid4()
        revision = ProjectDocumentRevision(
            id=revision_id,
            document_id=document.id,
            revision_number=(existing[0].revision_number + 1) if existing else 1,
            original_filename=safe_filename,
            safe_extension=PurePath(safe_filename).suffix.casefold(),
            media_type=media_type or "application/octet-stream",
            storage_key=object_storage_key(project_id, document.id, revision_id),
            size_bytes=staged.size_bytes,
            sha256=staged.sha256,
            note=note.strip() if note and note.strip() else None,
        )
        session.add(revision)
        session.flush()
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
        result = DocumentUploadRead(
            document=document_read(session, document),
            revision=revision_read(revision, sample=sample),
            is_new_document=is_new_document,
            created_revision=True,
            storage=_storage_summary(session, project_id),
        )
        session.commit()
        return result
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


def canonical_preview_media_type(revision: ProjectDocumentRevision, preview_kind: str) -> str:
    if preview_kind == "pdf":
        return "application/pdf"
    if preview_kind == "text":
        return "text/plain"
    return {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".gif": "image/gif",
        ".webp": "image/webp",
    }.get(revision.safe_extension.casefold(), "application/octet-stream")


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
    archive_revision_count = 0
    archive_size_bytes = 0
    settings = get_settings()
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
        archive_revision_count += len(selected_revisions)
        archive_size_bytes += sum(revision.size_bytes for revision in selected_revisions)
        if (
            archive_revision_count > settings.document_zip_max_revisions
            or archive_size_bytes > settings.document_zip_max_bytes
        ):
            raise DomainError(
                "DOCUMENT_ARCHIVE_TOO_LARGE",
                "La descarga supera el límite seguro de archivos o tamaño total.",
                status_code=413,
            )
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


def _document_snapshot(document: ProjectDocument) -> dict[str, object]:
    return {
        "id": str(document.id),
        "project_id": str(document.project_id),
        "category_id": str(document.category_id),
        "folder_id": str(document.folder_id) if document.folder_id else None,
        "title": document.title,
        "description": document.description,
        "deleted_at": document.deleted_at.isoformat() if document.deleted_at else None,
        "purge_after": document.purge_after.isoformat() if document.purge_after else None,
        "row_version": document.row_version,
    }


def _normalized_tag_key(value: str) -> str:
    return unicodedata.normalize("NFKC", normalize_tag_name(value)).casefold()


def _replace_document_tags(
    session: Session,
    document: ProjectDocument,
    tag_names: list[str],
) -> None:
    normalized = {_normalized_tag_key(name): name for name in tag_names}
    tags = repository.tags_by_normalized_names(
        session,
        document.project_id,
        set(normalized),
    )
    for key, display_name in normalized.items():
        if key not in tags:
            tag = DocumentTag(
                project_id=document.project_id,
                name=display_name,
                normalized_name=key,
            )
            session.add(tag)
            session.flush()
            tags[key] = tag
    for link in repository.document_tag_links(session, document.id):
        session.delete(link)
    session.flush()
    for key in normalized:
        session.add(
            ProjectDocumentTag(
                document_id=document.id,
                tag_id=tags[key].id,
                project_id=document.project_id,
            )
        )


def update_document(
    session: Session,
    project_id: UUID,
    document_id: UUID,
    data: ProjectDocumentUpdate,
    correlation_id: UUID,
) -> ProjectDocumentRead:
    try:
        require_document_project(session, project_id, mutation=True, for_update=True)
        initial = require_document(session, project_id, document_id)
        requested_folder_id = (
            data.folder_id if "folder_id" in data.model_fields_set else initial.folder_id
        )
        folder_ids = {
            folder_id
            for folder_id in (initial.folder_id, requested_folder_id)
            if folder_id is not None
        }
        locked_folders = repository.lock_folders(
            session,
            project_id,
            folder_ids,
            include_deleted=False,
        )
        if len(locked_folders) != len(folder_ids):
            raise DomainError(
                "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
            )
        folders = {folder.id: folder for folder in locked_folders}
        document = require_document(
            session,
            project_id,
            document_id,
            for_update=True,
        )
        if document.row_version != data.row_version:
            raise DomainError(
                "DOCUMENT_VERSION_CONFLICT",
                "Otra operaci\u00f3n actualiz\u00f3 este archivo.",
                status_code=409,
                field="row_version",
            )
        before = _document_snapshot(document)
        next_category_id = data.category_id or document.category_id
        next_folder_id = requested_folder_id
        if "category_id" in data.model_fields_set:
            require_category(session, next_category_id)
            if "folder_id" not in data.model_fields_set and document.category_id != next_category_id:
                next_folder_id = None
        if next_folder_id is not None:
            destination = folders[next_folder_id]
            if "category_id" in data.model_fields_set and destination.category_id != next_category_id:
                raise DomainError(
                    "DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404
                )
            next_category_id = destination.category_id
        next_title = data.name if "name" in data.model_fields_set else document.title
        duplicate = repository.find_active_document_by_title(
            session,
            project_id=project_id,
            category_id=next_category_id,
            folder_id=next_folder_id,
            normalized_title=document_title_key(next_title),
        )
        if duplicate is not None and duplicate.id != document.id:
            raise DomainError(
                "DOCUMENT_NAME_CONFLICT",
                "Ya existe un archivo con este nombre en el destino.",
                status_code=409,
                field="name",
            )
        document.title = next_title
        document.normalized_title = document_title_key(next_title)
        document.description = (
            data.description
            if "description" in data.model_fields_set
            else document.description
        )
        document.category_id = next_category_id
        document.folder_id = next_folder_id
        if data.tag_names is not None:
            _replace_document_tags(session, document, data.tag_names)
        document.row_version += 1
        session.flush()
        write_audit_event(
            session,
            entity_type="project_document",
            entity_id=document.id,
            action="update",
            before=before,
            after=_document_snapshot(document),
            correlation_id=correlation_id,
        )
        result = document_read(session, document)
        session.commit()
        return result
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "DOCUMENT_NAME_CONFLICT",
            "Ya existe un archivo con este nombre en el destino.",
            status_code=409,
        ) from exc
    except Exception:
        session.rollback()
        raise


def _subtree_folder_ids(
    folders: list[ProjectFolder], selected_ids: set[UUID]
) -> set[UUID]:
    expanded = set(selected_ids)
    changed = True
    while changed:
        before = len(expanded)
        expanded.update(folder.id for folder in folders if folder.parent_id in expanded)
        changed = len(expanded) != before
    return expanded


def _validate_versions(
    data: DocumentBulkSelection,
    folders: list[ProjectFolder],
    documents: list[ProjectDocument],
) -> None:
    found = {item.id: item for item in [*folders, *documents]}
    selected = set(data.folder_ids) | set(data.document_ids)
    if set(found) != selected:
        raise DomainError("DOCUMENT_NOT_FOUND", "Archivo o carpeta no encontrado.", status_code=404)
    if any(found[item_id].row_version != data.row_versions[item_id] for item_id in selected):
        raise DomainError(
            "DOCUMENT_VERSION_CONFLICT",
            "Otra operaci\u00f3n actualiz\u00f3 la selecci\u00f3n.",
            status_code=409,
            field="row_versions",
        )


def bulk_move(
    session: Session,
    project_id: UUID,
    data: DocumentBulkMove,
    correlation_id: UUID,
) -> DocumentMutationRead:
    try:
        require_document_project(session, project_id, mutation=True, for_update=True)
        require_category(session, data.category_id)
        all_folders = repository.list_project_folders(session, project_id, include_deleted=False)
        selected_folder_ids = set(data.folder_ids)
        subtree_ids = _subtree_folder_ids(all_folders, selected_folder_ids)
        lock_folder_ids = set(subtree_ids)
        if data.folder_id is not None:
            lock_folder_ids.add(data.folder_id)
        locked_folders = repository.lock_folders(
            session, project_id, lock_folder_ids, include_deleted=False
        )
        destination = next(
            (folder for folder in locked_folders if folder.id == data.folder_id), None
        )
        if data.folder_id is not None and destination is None:
            raise DomainError("DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404)
        if destination is not None and destination.category_id != data.category_id:
            raise DomainError("DOCUMENT_FOLDER_NOT_FOUND", "Carpeta no encontrada.", status_code=404)
        selected_folders = [folder for folder in locked_folders if folder.id in selected_folder_ids]
        tree_folders = [folder for folder in locked_folders if folder.id in subtree_ids]
        tree_document_ids = {
            document.id
            for document in repository.list_project_documents(
                session, project_id, include_deleted=False
            )
            if document.folder_id in subtree_ids
        }
        affected_document_ids = set(data.document_ids) | tree_document_ids
        affected_documents = repository.lock_documents(
            session, project_id, affected_document_ids, include_deleted=False
        )
        selected_documents = [
            document for document in affected_documents if document.id in set(data.document_ids)
        ]
        _validate_versions(data, selected_folders, selected_documents)
        for folder in selected_folders:
            if data.folder_id == folder.id or repository.folder_contains(
                session, project_id, folder.id, data.folder_id
            ):
                raise DomainError(
                    "DOCUMENT_FOLDER_CYCLE",
                    "Una carpeta no puede moverse dentro de s\u00ed misma.",
                    status_code=409,
                )
        folder_keys: set[tuple[UUID, UUID | None, str]] = set()
        for folder in selected_folders:
            key = (data.category_id, data.folder_id, folder.normalized_name)
            if key in folder_keys or repository.find_active_folder_by_name(
                session,
                project_id=project_id,
                category_id=data.category_id,
                parent_id=data.folder_id,
                normalized_name=folder.normalized_name,
                excluding_id=folder.id,
            ):
                raise DomainError(
                    "DOCUMENT_NAME_CONFLICT",
                    "Hay nombres repetidos en el destino.",
                    status_code=409,
                )
            folder_keys.add(key)
        document_names: set[str] = set()
        for document in selected_documents:
            if document.normalized_title in document_names:
                raise DomainError(
                    "DOCUMENT_NAME_CONFLICT",
                    "Hay nombres repetidos en el destino.",
                    status_code=409,
                )
            duplicate = repository.find_active_document_by_title(
                session,
                project_id=project_id,
                category_id=data.category_id,
                folder_id=data.folder_id,
                normalized_title=document.normalized_title,
            )
            if duplicate is not None and duplicate.id not in set(data.document_ids):
                raise DomainError(
                    "DOCUMENT_NAME_CONFLICT",
                    "Ya existe un archivo con este nombre en el destino.",
                    status_code=409,
                )
            document_names.add(document.normalized_title)
        category_changes = any(
            folder.category_id != data.category_id for folder in selected_folders
        )
        affected_folders = tree_folders if category_changes else selected_folders
        documents_to_change = affected_documents if category_changes else selected_documents
        for folder in affected_folders:
            before = _folder_snapshot(folder)
            if folder.id in selected_folder_ids:
                folder.parent_id = data.folder_id
            folder.category_id = data.category_id
            folder.row_version += 1
            write_audit_event(
                session,
                entity_type="project_folder",
                entity_id=folder.id,
                action="bulk_move",
                before=before,
                after=_folder_snapshot(folder),
                correlation_id=correlation_id,
            )
        for document in documents_to_change:
            before = _document_snapshot(document)
            document.category_id = data.category_id
            if document.id in set(data.document_ids) and document.folder_id not in subtree_ids:
                document.folder_id = data.folder_id
            document.row_version += 1
            write_audit_event(
                session,
                entity_type="project_document",
                entity_id=document.id,
                action="bulk_move",
                before=before,
                after=_document_snapshot(document),
                correlation_id=correlation_id,
            )
        result = DocumentMutationRead(
            document_count=len(documents_to_change), folder_count=len(affected_folders)
        )
        write_audit_event(
            session,
            entity_type="project_document_batch",
            entity_id=project_id,
            action="bulk_move",
            before=None,
            after=result.model_dump(),
            correlation_id=correlation_id,
        )
        session.commit()
        return result
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "DOCUMENT_NAME_CONFLICT", "Hay nombres repetidos en el destino.", status_code=409
        ) from exc
    except Exception:
        session.rollback()
        raise


def _selected_tree(
    session: Session,
    project_id: UUID,
    data: DocumentBulkSelection,
    *,
    deleted: bool,
) -> tuple[list[ProjectFolder], list[ProjectDocument]]:
    all_folders = repository.list_project_folders(session, project_id, include_deleted=True)
    explicit_folders = repository.lock_folders(
        session,
        project_id,
        set(data.folder_ids),
        include_deleted=True,
    )
    explicit_documents = repository.lock_documents(
        session,
        project_id,
        set(data.document_ids),
        include_deleted=True,
    )
    expected_deleted = (lambda value: value is not None) if deleted else (lambda value: value is None)
    if any(not expected_deleted(folder.deleted_at) for folder in explicit_folders) or any(
        not expected_deleted(document.deleted_at) for document in explicit_documents
    ):
        raise DomainError("DOCUMENT_NOT_FOUND", "Archivo o carpeta no encontrado.", status_code=404)
    _validate_versions(data, explicit_folders, explicit_documents)
    subtree_ids = _subtree_folder_ids(all_folders, set(data.folder_ids))
    folders = repository.lock_folders(
        session, project_id, subtree_ids, include_deleted=True
    )
    document_ids = set(data.document_ids) | {
        document.id
        for document in repository.list_project_documents(
            session, project_id, include_deleted=True
        )
        if document.folder_id in subtree_ids
    }
    documents = repository.lock_documents(
        session, project_id, document_ids, include_deleted=True
    )
    return folders, documents


def trash_selection(
    session: Session,
    project_id: UUID,
    data: DocumentBulkSelection,
    correlation_id: UUID,
) -> DocumentMutationRead:
    try:
        require_document_project(session, project_id, mutation=True, for_update=True)
        folders, documents = _selected_tree(
            session, project_id, data, deleted=False
        )
        now = datetime.now(timezone.utc)
        purge_after = now + timedelta(days=get_settings().document_trash_retention_days)
        for folder in folders:
            if folder.deleted_at is None:
                before = _folder_snapshot(folder)
                folder.deleted_at = now
                folder.purge_after = purge_after
                folder.row_version += 1
                write_audit_event(
                    session,
                    entity_type="project_folder",
                    entity_id=folder.id,
                    action="trash",
                    before=before,
                    after=_folder_snapshot(folder),
                    correlation_id=correlation_id,
                )
        for document in documents:
            if document.deleted_at is None:
                before = _document_snapshot(document)
                document.deleted_at = now
                document.purge_after = purge_after
                document.row_version += 1
                write_audit_event(
                    session,
                    entity_type="project_document",
                    entity_id=document.id,
                    action="trash",
                    before=before,
                    after=_document_snapshot(document),
                    correlation_id=correlation_id,
                )
        result = DocumentMutationRead(document_count=len(documents), folder_count=len(folders))
        write_audit_event(
            session,
            entity_type="project_document_batch",
            entity_id=project_id,
            action="trash",
            before=None,
            after=result.model_dump(),
            correlation_id=correlation_id,
        )
        session.commit()
        return result
    except Exception:
        session.rollback()
        raise


def restore_selection(
    session: Session,
    project_id: UUID,
    data: DocumentBulkSelection,
    correlation_id: UUID,
) -> DocumentMutationRead:
    try:
        require_document_project(session, project_id, mutation=True, for_update=True)
        folders, documents = _selected_tree(session, project_id, data, deleted=True)
        restore_folder_ids = {folder.id for folder in folders}
        all_folders = repository.list_project_folders(session, project_id, include_deleted=True)
        folder_map = {folder.id: folder for folder in all_folders}
        explicit_folder_ids = set(data.folder_ids)
        for folder in folders:
            if folder.id in explicit_folder_ids:
                parent = folder_map.get(folder.parent_id) if folder.parent_id else None
                if parent is None or (
                    parent.deleted_at is not None and parent.id not in restore_folder_ids
                ):
                    folder.parent_id = None
            duplicate = repository.find_active_folder_by_name(
                session,
                project_id=project_id,
                category_id=folder.category_id,
                parent_id=folder.parent_id,
                normalized_name=folder.normalized_name,
                excluding_id=folder.id,
            )
            if duplicate is not None:
                raise DomainError(
                    "DOCUMENT_RESTORE_NAME_CONFLICT",
                    "Ya existe un elemento con este nombre; elige otro destino.",
                    status_code=409,
                )
        for document in documents:
            if document.folder_id not in restore_folder_ids:
                parent = folder_map.get(document.folder_id) if document.folder_id else None
                if parent is None or parent.deleted_at is not None:
                    document.folder_id = None
            duplicate = repository.find_active_document_by_title(
                session,
                project_id=project_id,
                category_id=document.category_id,
                folder_id=document.folder_id,
                normalized_title=document.normalized_title,
            )
            if duplicate is not None and duplicate.id != document.id:
                raise DomainError(
                    "DOCUMENT_RESTORE_NAME_CONFLICT",
                    "Ya existe un elemento con este nombre; elige otro destino.",
                    status_code=409,
                )
        for folder in folders:
            before = _folder_snapshot(folder)
            folder.deleted_at = None
            folder.purge_after = None
            folder.row_version += 1
            write_audit_event(
                session,
                entity_type="project_folder",
                entity_id=folder.id,
                action="restore",
                before=before,
                after=_folder_snapshot(folder),
                correlation_id=correlation_id,
            )
        for document in documents:
            before = _document_snapshot(document)
            document.deleted_at = None
            document.purge_after = None
            document.row_version += 1
            write_audit_event(
                session,
                entity_type="project_document",
                entity_id=document.id,
                action="restore",
                before=before,
                after=_document_snapshot(document),
                correlation_id=correlation_id,
            )
        result = DocumentMutationRead(document_count=len(documents), folder_count=len(folders))
        write_audit_event(
            session,
            entity_type="project_document_batch",
            entity_id=project_id,
            action="restore",
            before=None,
            after=result.model_dump(),
            correlation_id=correlation_id,
        )
        session.commit()
        return result
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "DOCUMENT_RESTORE_NAME_CONFLICT",
            "Ya existe un elemento con este nombre; elige otro destino.",
            status_code=409,
        ) from exc
    except Exception:
        session.rollback()
        raise


def list_trash(
    session: Session,
    project_id: UUID,
    *,
    limit: int,
    offset: int,
) -> DocumentTrashPage:
    require_document_project(session, project_id, mutation=False)
    folders = [
        folder
        for folder in repository.list_project_folders(session, project_id, include_deleted=True)
        if folder.deleted_at is not None
    ]
    deleted_folder_ids = {folder.id for folder in folders}
    root_folders = [folder for folder in folders if folder.parent_id not in deleted_folder_ids]
    documents = [
        document
        for document in repository.list_project_documents(session, project_id, include_deleted=True)
        if document.deleted_at is not None and document.folder_id not in deleted_folder_ids
    ]
    entries: list[tuple[datetime, str, object]] = [
        (folder.deleted_at, "folder", folder) for folder in root_folders
    ] + [(document.deleted_at, "document", document) for document in documents]
    entries.sort(key=lambda item: (item[0], str(item[2].id)), reverse=True)
    total = len(entries)
    page = entries[offset : offset + limit]
    document_rows = [item for _, kind, item in page if kind == "document"]
    document_ids = [document.id for document in document_rows]
    revisions = repository.current_revisions(session, document_ids)
    categories = repository.categories_by_ids(
        session, {document.category_id for document in document_rows}
    )
    tags = repository.tags_by_document(session, document_ids)
    items: list[DocumentTrashItemRead] = []
    for _, kind, item in page:
        if kind == "folder":
            items.append(
                DocumentTrashItemRead(
                    kind="folder", folder=ProjectFolderRead.model_validate(item)
                )
            )
        else:
            revision, count = revisions[item.id]
            items.append(
                DocumentTrashItemRead(
                    kind="document",
                    document=_document_read(
                        item,
                        categories[item.category_id],
                        revision,
                        count,
                        tags[item.id],
                    ),
                )
            )
    return DocumentTrashPage(items=items, total=total, limit=limit, offset=offset)


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def purge_trash_item(
    session: Session,
    storage: DocumentStorage,
    project_id: UUID,
    kind: str,
    item_id: UUID,
    correlation_id: UUID,
) -> None:
    batch: QuarantineBatch | None = None
    try:
        require_document_project(session, project_id, mutation=True, for_update=True)
        all_folders = repository.list_project_folders(session, project_id, include_deleted=True)
        if kind == "folder":
            root = require_folder(
                session, project_id, item_id, include_deleted=True
            )
            folder_ids = _subtree_folder_ids(all_folders, {root.id})
            folders = repository.lock_folders(
                session, project_id, folder_ids, include_deleted=True
            )
            document_ids = {
                document.id
                for document in repository.list_project_documents(
                    session, project_id, include_deleted=True
                )
                if document.folder_id in folder_ids
            }
            documents = repository.lock_documents(
                session, project_id, document_ids, include_deleted=True
            )
        elif kind == "document":
            folders = []
            documents = repository.lock_documents(
                session, project_id, {item_id}, include_deleted=True
            )
            if len(documents) != 1:
                raise DomainError("DOCUMENT_NOT_FOUND", "Archivo no encontrado.", status_code=404)
        else:
            raise DomainError("DOCUMENT_NOT_FOUND", "Elemento no encontrado.", status_code=404)
        now = datetime.now(timezone.utc)
        targets = [*folders, *documents]
        if any(item.deleted_at is None for item in targets):
            raise DomainError("DOCUMENT_NOT_FOUND", "Elemento no encontrado.", status_code=404)
        if any(item.purge_after is None or now < _utc(item.purge_after) for item in targets):
            raise DomainError(
                "DOCUMENT_PURGE_NOT_READY",
                "A\u00fan est\u00e1 dentro de los 30 d\u00edas de recuperaci\u00f3n.",
                status_code=409,
            )
        revisions = repository.list_revisions_for_documents(
            session, [document.id for document in documents]
        )
        batch = storage.quarantine(
            [revision.storage_key for values in revisions.values() for revision in values],
            uuid4(),
        )
        for document in documents:
            write_audit_event(
                session,
                entity_type="project_document",
                entity_id=document.id,
                action="purge",
                before=_document_snapshot(document),
                after=None,
                correlation_id=correlation_id,
            )
        if documents:
            session.execute(
                delete(ProjectDocument).where(
                    ProjectDocument.id.in_([document.id for document in documents])
                )
            )
            session.flush()
        folder_map = {folder.id: folder for folder in all_folders}

        def depth(folder: ProjectFolder) -> int:
            result = 0
            current = folder
            visited: set[UUID] = set()
            while current.parent_id in folder_map:
                if current.id in visited:
                    raise DomainError("DOCUMENT_FOLDER_CYCLE", "Ciclo de carpetas.", status_code=409)
                visited.add(current.id)
                result += 1
                current = folder_map[current.parent_id]
            return result

        for folder in sorted(folders, key=lambda value: (depth(value), str(value.id)), reverse=True):
            write_audit_event(
                session,
                entity_type="project_folder",
                entity_id=folder.id,
                action="purge",
                before=_folder_snapshot(folder),
                after=None,
                correlation_id=correlation_id,
            )
            session.execute(delete(ProjectFolder).where(ProjectFolder.id == folder.id))
            session.flush()
        session.commit()
    except Exception:
        session.rollback()
        if batch is not None and batch.entries:
            storage.restore(batch)
        raise
    if batch is not None and batch.entries:
        document_lifecycle.finalize_quarantine(storage, batch)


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
