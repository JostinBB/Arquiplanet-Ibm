from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.resources import repository, service
from app.resources.schemas import (
    ResourceCreate,
    ResourcePriceCreate,
    ResourcePriceRead,
    ResourceRead,
    ResourceUpdate,
)


router = APIRouter(prefix="/resources", tags=["resources"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.post("", response_model=ResourceRead, status_code=status.HTTP_201_CREATED)
def create_resource(data: ResourceCreate, request: Request, session: SessionDependency):
    return service.create_resource(session, data, request.state.correlation_id)


@router.get("", response_model=list[ResourceRead])
def list_resources(session: SessionDependency, include_archived: bool = False):
    return repository.list_resources(session, include_archived=include_archived)


@router.get("/{resource_id}", response_model=ResourceRead)
def get_resource(
    resource_id: UUID,
    session: SessionDependency,
    include_archived: Annotated[bool, Query()] = False,
):
    return service.require_resource(session, resource_id, include_archived=include_archived)


@router.patch("/{resource_id}", response_model=ResourceRead)
def update_resource(resource_id: UUID, data: ResourceUpdate, request: Request, session: SessionDependency):
    return service.update_resource(session, resource_id, data, request.state.correlation_id)


@router.post("/{resource_id}/archive", response_model=ResourceRead)
def archive_resource(resource_id: UUID, request: Request, session: SessionDependency):
    return service.archive_resource(session, resource_id, request.state.correlation_id)


@router.post(
    "/{resource_id}/prices",
    response_model=ResourcePriceRead,
    status_code=status.HTTP_201_CREATED,
)
def add_price(
    resource_id: UUID,
    data: ResourcePriceCreate,
    request: Request,
    session: SessionDependency,
):
    return service.add_price(session, resource_id, data, request.state.correlation_id)


@router.get("/{resource_id}/prices", response_model=list[ResourcePriceRead])
def list_prices(resource_id: UUID, session: SessionDependency):
    service.require_resource(session, resource_id, include_archived=True)
    return repository.list_prices(session, resource_id)


@router.get("/{resource_id}/prices/suggestions", response_model=list[ResourcePriceRead])
def suggest_prices(resource_id: UUID, project_id: UUID, session: SessionDependency):
    return service.suggest_prices(session, resource_id, project_id)
