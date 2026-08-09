from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.documents import service
from app.documents.schemas import (
    DocumentCategoryRead,
    DocumentItemPage,
    ProjectFolderCreate,
    ProjectFolderRead,
    ProjectFolderUpdate,
)


router = APIRouter(prefix="/projects/{project_id}/documents", tags=["project documents"])
SessionDependency = Annotated[Session, Depends(get_session)]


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
