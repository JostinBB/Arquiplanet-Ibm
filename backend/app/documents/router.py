from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from starlette.background import BackgroundTask

from app.core.database import get_session
from app.documents import service
from app.documents.dependencies import get_document_storage
from app.documents.security import detected_preview_kind
from app.documents.storage import DocumentStorage
from app.documents.schemas import (
    DocumentCategoryRead,
    DocumentArchiveSelection,
    DocumentBulkMove,
    DocumentBulkSelection,
    DocumentItemPage,
    DocumentMutationRead,
    DocumentRevisionRead,
    DocumentUploadRead,
    DocumentTrashPage,
    ProjectDocumentRead,
    ProjectDocumentUpdate,
    ProjectFolderCreate,
    ProjectFolderRead,
    ProjectFolderUpdate,
)


router = APIRouter(prefix="/projects/{project_id}/documents", tags=["project documents"])
SessionDependency = Annotated[Session, Depends(get_session)]
StorageDependency = Annotated[DocumentStorage, Depends(get_document_storage)]


def _chunks(storage: DocumentStorage, storage_key: str):
    with storage.open(storage_key) as stream:
        while chunk := stream.read(1024 * 1024):
            yield chunk


def _download_response(
    storage: DocumentStorage,
    revision,
    *,
    inline: bool = False,
    media_type: str | None = None,
):
    if not storage.exists(revision.storage_key):
        from app.core.errors import DomainError

        raise DomainError(
            "DOCUMENT_OBJECT_MISSING",
            "El archivo físico no está disponible; revisa el almacenamiento.",
            status_code=409,
        )
    return StreamingResponse(
        _chunks(storage, revision.storage_key),
        media_type=media_type or revision.media_type,
        headers={
            "Content-Length": str(revision.size_bytes),
            "Content-Disposition": service.content_disposition(
                revision.original_filename, inline=inline
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/categories", response_model=list[DocumentCategoryRead])
def list_categories(project_id: UUID, session: SessionDependency):
    return service.list_categories(session, project_id)


@router.get("/folders", response_model=list[ProjectFolderRead])
def list_folders(
    project_id: UUID,
    session: SessionDependency,
    category_id: Annotated[UUID, Query()],
    parent_id: Annotated[UUID | None, Query()] = None,
    include_deleted: Annotated[bool, Query()] = False,
):
    return service.list_folders(
        session,
        project_id,
        category_id,
        parent_id,
        include_deleted=include_deleted,
    )


@router.post("/folders", response_model=ProjectFolderRead, status_code=status.HTTP_201_CREATED)
def create_folder(
    project_id: UUID,
    data: ProjectFolderCreate,
    request: Request,
    session: SessionDependency,
):
    return service.create_folder(
        session, project_id, data, request.state.correlation_id
    )


@router.patch("/folders/{folder_id}", response_model=ProjectFolderRead)
def update_folder(
    project_id: UUID,
    folder_id: UUID,
    data: ProjectFolderUpdate,
    request: Request,
    session: SessionDependency,
):
    return service.update_folder(
        session, project_id, folder_id, data, request.state.correlation_id
    )


@router.get("/items", response_model=DocumentItemPage)
def list_items(
    project_id: UUID,
    session: SessionDependency,
    category_id: Annotated[UUID, Query()],
    folder_id: Annotated[UUID | None, Query()] = None,
    q: Annotated[str | None, Query(max_length=255)] = None,
    item_type: Annotated[Literal["all", "folder", "document"], Query(alias="type")] = "all",
    sort: Annotated[Literal["name_asc", "name_desc", "updated_desc"], Query()] = "name_asc",
    include_deleted: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return service.list_items(
        session,
        project_id,
        category_id=category_id,
        folder_id=folder_id,
        query=q,
        item_type=item_type,
        sort=sort,
        include_deleted=include_deleted,
        limit=limit,
        offset=offset,
    )


def _archive_response(prepared):
    return FileResponse(
        prepared.path,
        media_type="application/zip",
        filename=prepared.download_name,
        headers={"X-Content-Type-Options": "nosniff"},
        background=BackgroundTask(prepared.path.unlink, missing_ok=True),
    )


@router.post("/download.zip")
def download_selected_archive(
    project_id: UUID,
    data: DocumentArchiveSelection,
    session: SessionDependency,
    storage: StorageDependency,
):
    prepared = service.prepare_document_archive(
        session,
        storage,
        project_id,
        selection=data,
        include_history=data.include_history,
    )
    return _archive_response(prepared)


@router.get("/download-all.zip")
def download_all_archive(
    project_id: UUID,
    session: SessionDependency,
    storage: StorageDependency,
    include_history: Annotated[bool, Query()] = False,
):
    prepared = service.prepare_document_archive(
        session,
        storage,
        project_id,
        selection=None,
        include_history=include_history,
    )
    return _archive_response(prepared)


@router.post("/upload", response_model=DocumentUploadRead, status_code=status.HTTP_201_CREATED)
def upload_document(
    project_id: UUID,
    request: Request,
    session: SessionDependency,
    storage: StorageDependency,
    file: Annotated[UploadFile, File()],
    category_id: Annotated[UUID, Form()],
    folder_id: Annotated[UUID | None, Form()] = None,
    title: Annotated[str | None, Form(max_length=255)] = None,
    note: Annotated[str | None, Form(max_length=500)] = None,
):
    return service.upload_document(
        session,
        storage,
        project_id,
        stream=file.file,
        filename=file.filename or "",
        media_type=file.content_type,
        category_id=category_id,
        folder_id=folder_id,
        title=title,
        note=note,
        correlation_id=request.state.correlation_id,
    )


@router.post(
    "/documents/{document_id}/revisions",
    response_model=DocumentUploadRead,
    status_code=status.HTTP_201_CREATED,
)
def add_revision(
    project_id: UUID,
    document_id: UUID,
    request: Request,
    session: SessionDependency,
    storage: StorageDependency,
    file: Annotated[UploadFile, File()],
    note: Annotated[str | None, Form(max_length=500)] = None,
):
    return service.upload_document(
        session,
        storage,
        project_id,
        stream=file.file,
        filename=file.filename or "",
        media_type=file.content_type,
        category_id=None,
        folder_id=None,
        title=None,
        note=note,
        correlation_id=request.state.correlation_id,
        document_id=document_id,
    )


@router.post("/bulk/move", response_model=DocumentMutationRead)
def bulk_move(
    project_id: UUID,
    data: DocumentBulkMove,
    request: Request,
    session: SessionDependency,
):
    return service.bulk_move(
        session, project_id, data, request.state.correlation_id
    )


@router.post("/trash", response_model=DocumentMutationRead)
def trash_selection(
    project_id: UUID,
    data: DocumentBulkSelection,
    request: Request,
    session: SessionDependency,
):
    return service.trash_selection(
        session, project_id, data, request.state.correlation_id
    )


@router.post("/restore", response_model=DocumentMutationRead)
def restore_selection(
    project_id: UUID,
    data: DocumentBulkSelection,
    request: Request,
    session: SessionDependency,
):
    return service.restore_selection(
        session, project_id, data, request.state.correlation_id
    )


@router.get("/trash", response_model=DocumentTrashPage)
def list_trash(
    project_id: UUID,
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    return service.list_trash(
        session, project_id, limit=limit, offset=offset
    )


@router.delete(
    "/trash/{kind}/{item_id}", status_code=status.HTTP_204_NO_CONTENT
)
def purge_trash_item(
    project_id: UUID,
    kind: Literal["folder", "document"],
    item_id: UUID,
    request: Request,
    session: SessionDependency,
    storage: StorageDependency,
) -> Response:
    service.purge_trash_item(
        session,
        storage,
        project_id,
        kind,
        item_id,
        request.state.correlation_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.patch("/documents/{document_id}", response_model=ProjectDocumentRead)
def update_document(
    project_id: UUID,
    document_id: UUID,
    data: ProjectDocumentUpdate,
    request: Request,
    session: SessionDependency,
):
    return service.update_document(
        session,
        project_id,
        document_id,
        data,
        request.state.correlation_id,
    )


@router.get("/documents/{document_id}", response_model=ProjectDocumentRead)
def get_document(project_id: UUID, document_id: UUID, session: SessionDependency):
    return service.get_document_detail(session, project_id, document_id)


@router.get(
    "/documents/{document_id}/revisions",
    response_model=list[DocumentRevisionRead],
)
def list_revisions(project_id: UUID, document_id: UUID, session: SessionDependency):
    return service.list_document_revisions(session, project_id, document_id)


@router.get("/documents/{document_id}/download")
def download_current(
    project_id: UUID,
    document_id: UUID,
    session: SessionDependency,
    storage: StorageDependency,
):
    revision = service.resolve_revision(session, project_id, document_id, None)
    return _download_response(storage, revision)


@router.get("/documents/{document_id}/revisions/{revision_id}/download")
def download_revision(
    project_id: UUID,
    document_id: UUID,
    revision_id: UUID,
    session: SessionDependency,
    storage: StorageDependency,
):
    revision = service.resolve_revision(
        session, project_id, document_id, revision_id
    )
    return _download_response(storage, revision)


@router.get("/documents/{document_id}/revisions/{revision_id}/preview")
def preview_revision(
    project_id: UUID,
    document_id: UUID,
    revision_id: UUID,
    session: SessionDependency,
    storage: StorageDependency,
):
    from app.core.errors import DomainError

    revision = service.resolve_revision(
        session, project_id, document_id, revision_id
    )
    if not storage.exists(revision.storage_key):
        raise DomainError(
            "DOCUMENT_OBJECT_MISSING",
            "El archivo físico no está disponible; revisa el almacenamiento.",
            status_code=409,
        )
    with storage.open(revision.storage_key) as stream:
        sample = stream.read(1024 * 1024)
    preview_kind = detected_preview_kind(
        revision.original_filename, revision.media_type, sample
    )
    if preview_kind is None:
        raise DomainError(
            "DOCUMENT_PREVIEW_UNAVAILABLE",
            "Este formato se puede descargar, pero no previsualizar.",
            status_code=415,
        )
    return _download_response(
        storage,
        revision,
        inline=True,
        media_type=service.canonical_preview_media_type(revision, preview_kind),
    )
