from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.apus import repository, service
from app.apus.schemas import (
    ApuComponentCreate,
    ApuCopyRequest,
    ApuCreate,
    ApuDetail,
    ApuRead,
    ApuVersionRead,
    DuplicateRequest,
    PublishRequest,
    VersionMutation,
    VersionUpdate,
)
from app.core.database import get_session


router = APIRouter(prefix="/apus", tags=["apus"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.post("", response_model=ApuDetail, status_code=status.HTTP_201_CREATED)
def create_apu(data: ApuCreate, request: Request, session: SessionDependency):
    return service.create_apu(session, data, request.state.correlation_id)


@router.get("", response_model=list[ApuRead])
def list_apus(
    session: SessionDependency,
    include_archived: bool = False,
    scope: str | None = None,
    project_id: UUID | None = None,
    classification: str | None = None,
    status: str | None = None,
    q: str | None = None,
):
    return repository.list_apus(
        session,
        include_archived=include_archived,
        scope=scope,
        project_id=project_id,
        classification=classification,
        status=status,
        query=q,
    )


@router.post("/copy-to-project", response_model=list[ApuDetail], status_code=status.HTTP_201_CREATED)
def copy_to_project(data: ApuCopyRequest, request: Request, session: SessionDependency):
    return service.copy_to_project(session, data, request.state.correlation_id)


@router.get("/{apu_id}", response_model=ApuDetail)
def get_apu(apu_id: UUID, session: SessionDependency):
    return service.require_apu(session, apu_id)


@router.post(
    "/{apu_id}/versions/{version_id}/components",
    response_model=ApuDetail,
    status_code=status.HTTP_201_CREATED,
)
def add_component(
    apu_id: UUID,
    version_id: UUID,
    data: ApuComponentCreate,
    request: Request,
    session: SessionDependency,
):
    return service.add_component(session, apu_id, version_id, data, request.state.correlation_id)


@router.patch("/{apu_id}/versions/{version_id}", response_model=ApuVersionRead)
def update_version(
    apu_id: UUID,
    version_id: UUID,
    data: VersionUpdate,
    request: Request,
    session: SessionDependency,
):
    return service.update_version(session, apu_id, version_id, data, request.state.correlation_id)


@router.post("/{apu_id}/versions/{version_id}/recalculate", response_model=ApuVersionRead)
def recalculate(
    apu_id: UUID,
    version_id: UUID,
    data: VersionMutation,
    request: Request,
    session: SessionDependency,
):
    return service.recalculate(
        session,
        apu_id,
        version_id,
        data.row_version,
        request.state.correlation_id,
    )


@router.post("/{apu_id}/versions/{version_id}/publish", response_model=ApuVersionRead)
def publish(
    apu_id: UUID,
    version_id: UUID,
    data: PublishRequest,
    request: Request,
    session: SessionDependency,
):
    return service.publish(session, apu_id, version_id, data, request.state.correlation_id)


@router.post(
    "/{apu_id}/versions/{version_id}/duplicate",
    response_model=ApuVersionRead,
    status_code=status.HTTP_201_CREATED,
)
def duplicate(
    apu_id: UUID,
    version_id: UUID,
    data: DuplicateRequest,
    request: Request,
    session: SessionDependency,
):
    return service.duplicate(session, apu_id, version_id, data, request.state.correlation_id)
