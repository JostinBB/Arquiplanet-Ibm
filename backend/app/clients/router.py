from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from app.clients import repository, service
from app.clients.schemas import ClientCreate, ClientRead, ClientUpdate
from app.core.database import get_session


router = APIRouter(prefix="/clients", tags=["clients"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.post("", response_model=ClientRead, status_code=status.HTTP_201_CREATED)
def create_client(data: ClientCreate, request: Request, session: SessionDependency):
    return service.create_client(session, data, request.state.correlation_id)


@router.get("", response_model=list[ClientRead])
def list_clients(
    session: SessionDependency,
    q: Annotated[str | None, Query(max_length=100)] = None,
    include_archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
):
    return repository.list_clients(
        session,
        query=q,
        include_archived=include_archived,
        limit=limit,
    )


@router.get("/{client_id}", response_model=ClientRead)
def get_client(
    client_id: UUID,
    session: SessionDependency,
    include_archived: Annotated[bool, Query()] = False,
):
    return service.require_client(
        session,
        client_id,
        include_archived=include_archived,
    )


@router.patch("/{client_id}", response_model=ClientRead)
def update_client(
    client_id: UUID,
    data: ClientUpdate,
    request: Request,
    session: SessionDependency,
):
    return service.update_client(session, client_id, data, request.state.correlation_id)


@router.post("/{client_id}/archive", response_model=ClientRead)
def archive_client(client_id: UUID, request: Request, session: SessionDependency):
    return service.archive_client(session, client_id, request.state.correlation_id)
