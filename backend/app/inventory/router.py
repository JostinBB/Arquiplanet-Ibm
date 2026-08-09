from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.inventory import repository, service
from app.inventory.schemas import (
    InventoryBalanceRead,
    InventoryDocumentCreate,
    InventoryDocumentRead,
    InventoryDocumentUpdate,
    InventoryDocumentWithMovementsCreate,
    InventoryMovementCreate,
    InventoryMovementRead,
    InventoryReverse,
    WarehouseCreate,
    WarehouseRead,
    WarehouseUpdate,
)


SessionDependency = Annotated[Session, Depends(get_session)]
warehouse_router = APIRouter(prefix="/warehouses", tags=["warehouses"])
router = APIRouter(prefix="/inventory", tags=["inventory"])


@warehouse_router.post("", response_model=WarehouseRead, status_code=status.HTTP_201_CREATED)
def create_warehouse(
    data: WarehouseCreate, request: Request, session: SessionDependency
):
    warehouse = service.create_warehouse(session, data, request.state.correlation_id)
    return service.warehouse_snapshot(session, warehouse)


@warehouse_router.get("", response_model=list[WarehouseRead])
def list_warehouses(session: SessionDependency):
    return [
        service.warehouse_snapshot(session, warehouse)
        for warehouse in repository.list_warehouses(session)
    ]


@warehouse_router.patch("/{warehouse_id}", response_model=WarehouseRead)
def update_warehouse(
    warehouse_id: UUID,
    data: WarehouseUpdate,
    request: Request,
    session: SessionDependency,
):
    warehouse = service.update_warehouse(
        session, warehouse_id, data, request.state.correlation_id
    )
    return service.warehouse_snapshot(session, warehouse)


@warehouse_router.post("/{warehouse_id}/archive", response_model=WarehouseRead)
def archive_warehouse(
    warehouse_id: UUID, request: Request, session: SessionDependency
):
    warehouse = service.archive_warehouse(
        session, warehouse_id, request.state.correlation_id
    )
    return service.warehouse_snapshot(session, warehouse)


@router.get("/balances", response_model=list[InventoryBalanceRead])
def list_balances(
    session: SessionDependency,
    project_id: UUID | None = None,
    warehouse_id: UUID | None = None,
    resource_id: UUID | None = None,
):
    return service.list_balances(
        session,
        project_id=project_id,
        warehouse_id=warehouse_id,
        resource_id=resource_id,
    )


@router.post(
    "/documents",
    response_model=InventoryDocumentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_document(
    data: InventoryDocumentCreate, request: Request, session: SessionDependency
):
    document = service.create_document(session, data, request.state.correlation_id)
    return service.document_snapshot(session, document)


@router.post(
    "/documents/with-movements",
    response_model=InventoryDocumentRead,
    status_code=status.HTTP_201_CREATED,
)
def create_document_with_movements(
    data: InventoryDocumentWithMovementsCreate,
    request: Request,
    session: SessionDependency,
):
    document = service.create_document_with_movements(
        session, data, request.state.correlation_id
    )
    return service.document_snapshot(session, document)


@router.get("/documents", response_model=list[InventoryDocumentRead])
def list_documents(session: SessionDependency):
    return [
        service.document_snapshot(session, document)
        for document in repository.list_documents(session)
    ]


@router.get("/documents/{document_id}", response_model=InventoryDocumentRead)
def get_document(document_id: UUID, session: SessionDependency):
    return service.document_snapshot(session, service.require_document(session, document_id))


@router.patch("/documents/{document_id}", response_model=InventoryDocumentRead)
def update_document(
    document_id: UUID,
    data: InventoryDocumentUpdate,
    request: Request,
    session: SessionDependency,
):
    document = service.update_document(
        session, document_id, data, request.state.correlation_id
    )
    return service.document_snapshot(session, document)


@router.post(
    "/documents/{document_id}/movements",
    response_model=InventoryMovementRead,
    status_code=status.HTTP_201_CREATED,
)
def add_movement(
    document_id: UUID,
    data: InventoryMovementCreate,
    request: Request,
    session: SessionDependency,
):
    movement = service.add_movement(
        session, document_id, data, request.state.correlation_id
    )
    return service._movement_snapshot(movement)


@router.delete(
    "/documents/{document_id}/movements/{movement_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_movement(
    document_id: UUID,
    movement_id: UUID,
    request: Request,
    session: SessionDependency,
) -> Response:
    service.delete_movement(
        session, document_id, movement_id, request.state.correlation_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/documents/{document_id}/post", response_model=InventoryDocumentRead)
def post_document(document_id: UUID, request: Request, session: SessionDependency):
    document = service.post_document(
        session, document_id, request.state.correlation_id
    )
    return service.document_snapshot(session, document)


@router.post("/documents/{document_id}/reverse", response_model=InventoryDocumentRead)
def reverse_document(
    document_id: UUID,
    data: InventoryReverse,
    request: Request,
    session: SessionDependency,
):
    document = service.reverse_document(
        session, document_id, data.reason, request.state.correlation_id
    )
    return service.document_snapshot(session, document)
