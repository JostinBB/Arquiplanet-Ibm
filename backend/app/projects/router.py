from typing import Annotated
from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.documents.dependencies import get_document_storage
from app.documents.storage import DocumentStorage
from app.projects import repository, service
from app.projects import dashboard as dashboard_service
from app.projects.schemas import (
    ProjectCreate,
    ProjectDashboardRead,
    ProjectOnboardingCreate,
    ProjectOnboardingRead,
    ProjectRead,
    ProjectUpdate,
    UnitCreate,
    UnitRead,
)


project_router = APIRouter(prefix="/projects", tags=["projects"])
unit_router = APIRouter(prefix="/units", tags=["units"])
SessionDependency = Annotated[Session, Depends(get_session)]
StorageDependency = Annotated[DocumentStorage, Depends(get_document_storage)]


@project_router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(data: ProjectCreate, request: Request, session: SessionDependency):
    return service.create_project(session, data, request.state.correlation_id)


@project_router.get("", response_model=list[ProjectRead])
def list_projects(session: SessionDependency, include_archived: bool = False):
    return repository.list_projects(session, include_archived=include_archived)


@project_router.post(
    "/onboard",
    response_model=ProjectOnboardingRead,
    status_code=status.HTTP_201_CREATED,
)
def onboard_project(
    data: ProjectOnboardingCreate,
    request: Request,
    session: SessionDependency,
):
    return service.onboard_project(session, data, request.state.correlation_id)


@project_router.get(
    "/{project_id}/dashboard",
    response_model=ProjectDashboardRead,
)
def project_dashboard(
    project_id: UUID,
    as_of: Annotated[date, Query()],
    session: SessionDependency,
):
    return dashboard_service.get_project_dashboard(session, project_id, as_of)


@project_router.get("/{project_id}", response_model=ProjectRead)
def get_project(
    project_id: UUID,
    session: SessionDependency,
    include_archived: Annotated[bool, Query()] = False,
):
    return service.require_project(session, project_id, include_archived=include_archived)


@project_router.patch("/{project_id}", response_model=ProjectRead)
def update_project(project_id: UUID, data: ProjectUpdate, request: Request, session: SessionDependency):
    return service.update_project(session, project_id, data, request.state.correlation_id)


@project_router.post("/{project_id}/archive", response_model=ProjectRead)
def archive_project(project_id: UUID, request: Request, session: SessionDependency):
    return service.archive_project(session, project_id, request.state.correlation_id)


@project_router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(
    project_id: UUID,
    request: Request,
    session: SessionDependency,
    storage: StorageDependency,
) -> Response:
    service.delete_project(
        session,
        storage,
        project_id,
        request.state.correlation_id,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@unit_router.post("", response_model=UnitRead, status_code=status.HTTP_201_CREATED)
def create_unit(data: UnitCreate, request: Request, session: SessionDependency):
    return service.create_unit(session, data, request.state.correlation_id)


@unit_router.get("", response_model=list[UnitRead])
def list_units(session: SessionDependency):
    return repository.list_units(session)
