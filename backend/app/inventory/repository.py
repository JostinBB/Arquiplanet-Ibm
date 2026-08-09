from decimal import Decimal
from uuid import UUID

from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session

from app.inventory.models import (
    InventoryDocument,
    InventoryMovement,
    Warehouse,
    WarehouseProject,
)
from app.projects.models import Unit
from app.resources.models import Resource
from app.inventory.calculator import weighted_average_cents


PUBLISHED_STATUSES = ("posted", "reversed")


def get_warehouse(
    session: Session,
    warehouse_id: UUID,
    *,
    for_update: bool = False,
) -> Warehouse | None:
    statement = select(Warehouse).where(Warehouse.id == warehouse_id)
    if for_update:
        statement = statement.with_for_update(of=Warehouse).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def get_warehouse_by_location_name(
    session: Session,
    *,
    canton_id: UUID,
    parish_id: UUID | None,
    name: str,
) -> Warehouse | None:
    statement = select(Warehouse).where(
        Warehouse.canton_id == canton_id,
        Warehouse.name == name,
    )
    if parish_id is None:
        statement = statement.where(Warehouse.parish_id.is_(None))
    else:
        statement = statement.where(Warehouse.parish_id == parish_id)
    return session.scalar(statement)


def list_warehouses(session: Session) -> list[Warehouse]:
    return list(
        session.scalars(
            select(Warehouse)
            .where(Warehouse.archived_at.is_(None))
            .order_by(Warehouse.name, Warehouse.id)
        ).all()
    )


def warehouse_projects(session: Session, warehouse_id: UUID) -> list[WarehouseProject]:
    return list(
        session.scalars(
            select(WarehouseProject)
            .where(WarehouseProject.warehouse_id == warehouse_id)
            .order_by(WarehouseProject.project_id)
        ).all()
    )


def warehouse_has_nonzero_published_balance(
    session: Session, warehouse_id: UUID
) -> bool:
    resource_id = session.scalar(
        select(InventoryMovement.resource_id)
        .join(InventoryDocument, InventoryDocument.id == InventoryMovement.document_id)
        .where(
            InventoryDocument.status.in_(PUBLISHED_STATUSES),
            InventoryMovement.warehouse_id == warehouse_id,
        )
        .group_by(InventoryMovement.resource_id)
        .having(func.sum(InventoryMovement.quantity_delta) != 0)
        .limit(1)
    )
    return resource_id is not None


def resource_has_nonzero_published_balance(
    session: Session, resource_id: UUID
) -> bool:
    warehouse_id = session.scalar(
        select(InventoryMovement.warehouse_id)
        .join(InventoryDocument, InventoryDocument.id == InventoryMovement.document_id)
        .where(
            InventoryDocument.status.in_(PUBLISHED_STATUSES),
            InventoryMovement.resource_id == resource_id,
        )
        .group_by(InventoryMovement.warehouse_id)
        .having(func.sum(InventoryMovement.quantity_delta) != 0)
        .limit(1)
    )
    return warehouse_id is not None


def resource_has_published_movements(session: Session, resource_id: UUID) -> bool:
    movement_id = session.scalar(
        select(InventoryMovement.id)
        .join(InventoryDocument, InventoryDocument.id == InventoryMovement.document_id)
        .where(
            InventoryDocument.status.in_(PUBLISHED_STATUSES),
            InventoryMovement.resource_id == resource_id,
        )
        .limit(1)
    )
    return movement_id is not None


def warehouse_has_draft_document_references(
    session: Session, warehouse_id: UUID
) -> bool:
    movement_id = session.scalar(
        select(InventoryMovement.id)
        .join(InventoryDocument, InventoryDocument.id == InventoryMovement.document_id)
        .where(
            InventoryDocument.status == "draft",
            InventoryMovement.warehouse_id == warehouse_id,
        )
        .limit(1)
    )
    return movement_id is not None


def get_document(
    session: Session,
    document_id: UUID,
    *,
    for_update: bool = False,
) -> InventoryDocument | None:
    statement = select(InventoryDocument).where(InventoryDocument.id == document_id)
    if for_update:
        statement = statement.with_for_update(of=InventoryDocument).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def list_documents(session: Session) -> list[InventoryDocument]:
    return list(
        session.scalars(
            select(InventoryDocument).order_by(
                InventoryDocument.occurred_on.desc(),
                InventoryDocument.display_number.desc(),
            )
        ).all()
    )


def list_movements(session: Session, document_id: UUID) -> list[InventoryMovement]:
    return list(
        session.scalars(
            select(InventoryMovement)
            .where(InventoryMovement.document_id == document_id)
            .order_by(InventoryMovement.sort_order, InventoryMovement.created_at, InventoryMovement.id)
        ).all()
    )


def get_movement(
    session: Session, document_id: UUID, movement_id: UUID
) -> InventoryMovement | None:
    return session.scalar(
        select(InventoryMovement).where(
            InventoryMovement.id == movement_id,
            InventoryMovement.document_id == document_id,
        )
    )


def lock_warehouses(session: Session, warehouse_ids: set[UUID]) -> list[Warehouse]:
    ordered_ids = sorted(warehouse_ids, key=str)
    if not ordered_ids:
        return []
    return list(
        session.scalars(
            select(Warehouse)
            .where(Warehouse.id.in_(ordered_ids))
            .order_by(Warehouse.id)
            .with_for_update(of=Warehouse)
            .execution_options(populate_existing=True)
        ).all()
    )


def lock_resources(session: Session, resource_ids: set[UUID]) -> list[Resource]:
    ordered_ids = sorted(resource_ids, key=str)
    if not ordered_ids:
        return []
    return list(
        session.scalars(
            select(Resource)
            .where(Resource.id.in_(ordered_ids))
            .order_by(Resource.id)
            .with_for_update(of=Resource)
            .execution_options(populate_existing=True)
        ).all()
    )


def published_balance(
    session: Session, warehouse_id: UUID, resource_id: UUID
) -> Decimal:
    value = session.scalar(
        select(func.coalesce(func.sum(InventoryMovement.quantity_delta), 0))
        .join(InventoryDocument, InventoryDocument.id == InventoryMovement.document_id)
        .where(
            InventoryDocument.status.in_(PUBLISHED_STATUSES),
            InventoryMovement.warehouse_id == warehouse_id,
            InventoryMovement.resource_id == resource_id,
        )
    )
    return Decimal(value)


def weighted_average_unit_cost(
    session: Session,
    warehouse_id: UUID,
    resource_id: UUID,
    *,
    exclude_document_id: UUID,
) -> int | None:
    rows = session.execute(
        select(
            InventoryMovement.quantity_delta,
            InventoryMovement.unit_cost_cents,
        )
        .join(InventoryDocument, InventoryDocument.id == InventoryMovement.document_id)
        .where(
            InventoryDocument.status.in_(PUBLISHED_STATUSES),
            InventoryMovement.warehouse_id == warehouse_id,
            InventoryMovement.resource_id == resource_id,
            InventoryMovement.document_id != exclude_document_id,
            InventoryMovement.unit_cost_cents.is_not(None),
        )
        .order_by(InventoryDocument.posted_at, InventoryMovement.id)
    ).all()
    return weighted_average_cents(
        (Decimal(row.quantity_delta), int(row.unit_cost_cents)) for row in rows
    )


def list_balances(
    session: Session,
    *,
    project_id: UUID | None = None,
    warehouse_id: UUID | None = None,
    resource_id: UUID | None = None,
) -> list[dict]:
    statement = (
        select(
            InventoryMovement.warehouse_id,
            Warehouse.name.label("warehouse_name"),
            InventoryMovement.resource_id,
            Resource.name.label("resource_name"),
            Unit.symbol.label("unit_symbol"),
            Resource.inventory_policy,
            func.sum(InventoryMovement.quantity_delta).label("quantity"),
        )
        .join(InventoryDocument, InventoryDocument.id == InventoryMovement.document_id)
        .join(Warehouse, Warehouse.id == InventoryMovement.warehouse_id)
        .join(Resource, Resource.id == InventoryMovement.resource_id)
        .join(Unit, Unit.id == Resource.unit_id)
        .where(InventoryDocument.status.in_(PUBLISHED_STATUSES))
    )
    if warehouse_id is not None:
        statement = statement.where(InventoryMovement.warehouse_id == warehouse_id)
    if resource_id is not None:
        statement = statement.where(InventoryMovement.resource_id == resource_id)
    if project_id is not None:
        statement = statement.where(
            exists(
                select(WarehouseProject.warehouse_id).where(
                    WarehouseProject.warehouse_id == InventoryMovement.warehouse_id,
                    WarehouseProject.project_id == project_id,
                )
            )
        )
    statement = statement.group_by(
        InventoryMovement.warehouse_id,
        Warehouse.name,
        InventoryMovement.resource_id,
        Resource.name,
        Unit.symbol,
        Resource.inventory_policy,
    ).order_by(Warehouse.name, Resource.name)

    balances = []
    for row in session.execute(statement).all():
        quantity = Decimal(row.quantity)
        if quantity == 0:
            continue
        project_ids = list(
            session.scalars(
                select(WarehouseProject.project_id)
                .where(WarehouseProject.warehouse_id == row.warehouse_id)
                .order_by(WarehouseProject.project_id)
            ).all()
        )
        balances.append(
            {
                "warehouse_id": row.warehouse_id,
                "warehouse_name": row.warehouse_name,
                "resource_id": row.resource_id,
                "resource_name": row.resource_name,
                "unit_symbol": row.unit_symbol,
                "inventory_policy": row.inventory_policy,
                "project_ids": project_ids,
                "quantity": quantity,
            }
        )
    return balances
