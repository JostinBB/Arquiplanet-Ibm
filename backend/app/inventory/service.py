from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.budgets.models import Budget, BudgetItem, BudgetSection
from app.core.audit import write_audit_event
from app.core.codes import next_code, next_number
from app.core.errors import DomainError
from app.inventory import repository
from app.inventory.calculator import movement_total_cents
from app.inventory.models import (
    InventoryDocument,
    InventoryMovement,
    Warehouse,
    WarehouseProject,
)
from app.inventory.schemas import (
    InventoryDocumentCreate,
    InventoryDocumentUpdate,
    InventoryDocumentWithMovementsCreate,
    InventoryMovementCreate,
    WarehouseCreate,
    WarehouseUpdate,
)
from app.locations.repository import validate_location
from app.projects.models import Project
from app.resources.models import Resource


def _movement_snapshot(movement: InventoryMovement) -> dict:
    return {
        "id": str(movement.id),
        "document_id": str(movement.document_id),
        "warehouse_id": str(movement.warehouse_id),
        "resource_id": str(movement.resource_id),
        "budget_item_id": str(movement.budget_item_id) if movement.budget_item_id else None,
        "quantity_delta": format(movement.quantity_delta, ".6f"),
        "unit_cost_cents": movement.unit_cost_cents,
        "total_cost_cents": movement.total_cost_cents,
        "notes": movement.notes,
        "sort_order": movement.sort_order,
        "created_at": movement.created_at,
    }


def document_snapshot(session: Session, document: InventoryDocument) -> dict:
    return {
        "id": document.id,
        "display_number": document.display_number,
        "document_type": document.document_type,
        "status": document.status,
        "project_id": document.project_id,
        "occurred_on": document.occurred_on,
        "reference": document.reference,
        "responsible": document.responsible,
        "reason": document.reason,
        "reverses_document_id": document.reverses_document_id,
        "posted_at": document.posted_at,
        "row_version": document.row_version,
        "created_at": document.created_at,
        "updated_at": document.updated_at,
        "movements": [
            _movement_snapshot(movement)
            for movement in repository.list_movements(session, document.id)
        ],
    }


def warehouse_snapshot(session: Session, warehouse: Warehouse) -> dict:
    associations = repository.warehouse_projects(session, warehouse.id)
    return {
        "id": warehouse.id,
        "display_number": warehouse.display_number,
        "code": warehouse.code,
        "name": warehouse.name,
        "canton_id": warehouse.canton_id,
        "parish_id": warehouse.parish_id,
        "address": warehouse.address,
        "project_ids": [association.project_id for association in associations],
        "default_project_id": next(
            (
                association.project_id
                for association in associations
                if association.is_default
            ),
            None,
        ),
        "row_version": warehouse.row_version,
        "archived_at": warehouse.archived_at,
        "created_at": warehouse.created_at,
        "updated_at": warehouse.updated_at,
    }


def _require_projects(session: Session, project_ids: set[UUID]) -> None:
    if not project_ids:
        return
    found = set(
        session.scalars(select(Project.id).where(Project.id.in_(project_ids))).all()
    )
    if found != project_ids:
        raise DomainError(
            "PROJECT_NOT_FOUND",
            "Uno de los proyectos seleccionados no existe.",
            status_code=404,
            field="project_ids",
        )


def _replace_warehouse_projects(
    session: Session,
    warehouse: Warehouse,
    project_ids: set[UUID],
    default_project_id: UUID | None,
) -> None:
    if default_project_id is not None:
        project_ids.add(default_project_id)
        session.execute(
            update(WarehouseProject)
            .where(WarehouseProject.project_id == default_project_id)
            .values(is_default=False)
        )
    for association in repository.warehouse_projects(session, warehouse.id):
        session.delete(association)
    session.flush()
    session.add_all(
        WarehouseProject(
            warehouse_id=warehouse.id,
            project_id=project_id,
            is_default=project_id == default_project_id,
        )
        for project_id in sorted(project_ids, key=str)
    )


def create_warehouse(
    session: Session, data: WarehouseCreate, correlation_id: UUID
) -> Warehouse:
    validate_location(session, data.canton_id, data.parish_id)
    if repository.get_warehouse_by_location_name(
        session,
        canton_id=data.canton_id,
        parish_id=data.parish_id,
        name=data.name,
    ):
        raise DomainError(
            "WAREHOUSE_NAME_EXISTS",
            "Ya existe una bodega con ese nombre en la ubicaciÃ³n seleccionada.",
            status_code=409,
            field="name",
        )
    project_ids = set(data.project_ids)
    if data.default_project_id is not None:
        project_ids.add(data.default_project_id)
    _require_projects(session, project_ids)
    warehouse = Warehouse(
        display_number=next_number(session, "warehouse"),
        code=next_code(session, "warehouse:code", "BOD"),
        name=data.name.strip(),
        canton_id=data.canton_id,
        parish_id=data.parish_id,
        address=data.address,
    )
    session.add(warehouse)
    session.flush()
    _replace_warehouse_projects(
        session, warehouse, project_ids, data.default_project_id
    )
    session.flush()
    after = warehouse_snapshot(session, warehouse)
    write_audit_event(
        session,
        entity_type="warehouse",
        entity_id=warehouse.id,
        action="create",
        before=None,
        after=after,
        correlation_id=correlation_id,
    )
    session.commit()
    return warehouse


def require_warehouse(
    session: Session, warehouse_id: UUID, *, for_update: bool = False
) -> Warehouse:
    warehouse = repository.get_warehouse(
        session, warehouse_id, for_update=for_update
    )
    if warehouse is None or warehouse.archived_at is not None:
        raise DomainError("WAREHOUSE_NOT_FOUND", "Bodega no encontrada.", status_code=404)
    return warehouse


def update_warehouse(
    session: Session,
    warehouse_id: UUID,
    data: WarehouseUpdate,
    correlation_id: UUID,
) -> Warehouse:
    warehouse = require_warehouse(session, warehouse_id, for_update=True)
    before = warehouse_snapshot(session, warehouse)
    updates = data.model_dump(exclude_unset=True)
    next_canton_id = updates.get("canton_id", warehouse.canton_id)
    next_parish_id = updates.get("parish_id", warehouse.parish_id)
    validate_location(session, next_canton_id, next_parish_id)
    next_name = updates.get("name", warehouse.name)
    existing = repository.get_warehouse_by_location_name(
        session,
        canton_id=next_canton_id,
        parish_id=next_parish_id,
        name=next_name,
    )
    if existing is not None and existing.id != warehouse.id:
        raise DomainError(
            "WAREHOUSE_NAME_EXISTS",
            "Ya existe una bodega con ese nombre en la ubicaciÃ³n seleccionada.",
            status_code=409,
            field="name",
        )
    for field in ("name", "canton_id", "parish_id", "address"):
        if field in updates:
            setattr(warehouse, field, updates[field])
    if "project_ids" in updates or "default_project_id" in updates:
        current = repository.warehouse_projects(session, warehouse.id)
        project_ids = set(
            updates.get("project_ids", [association.project_id for association in current])
        )
        default_project_id = updates.get(
            "default_project_id",
            next(
                (association.project_id for association in current if association.is_default),
                None,
            ),
        )
        if default_project_id is not None:
            project_ids.add(default_project_id)
        _require_projects(session, project_ids)
        _replace_warehouse_projects(
            session, warehouse, project_ids, default_project_id
        )
    warehouse.row_version += 1
    session.flush()
    write_audit_event(
        session,
        entity_type="warehouse",
        entity_id=warehouse.id,
        action="update",
        before=before,
        after=warehouse_snapshot(session, warehouse),
        correlation_id=correlation_id,
    )
    session.commit()
    return warehouse


def archive_warehouse(
    session: Session, warehouse_id: UUID, correlation_id: UUID
) -> Warehouse:
    try:
        warehouse = require_warehouse(session, warehouse_id, for_update=True)
        if repository.warehouse_has_nonzero_published_balance(session, warehouse.id):
            raise DomainError(
                "WAREHOUSE_HAS_STOCK",
                "No se puede archivar la bodega mientras tenga existencias publicadas.",
                status_code=409,
            )
        if repository.warehouse_has_draft_document_references(session, warehouse.id):
            raise DomainError(
                "WAREHOUSE_HAS_DRAFT_DOCUMENTS",
                "No se puede archivar la bodega mientras esté usada por documentos en borrador.",
                status_code=409,
            )
        before = warehouse_snapshot(session, warehouse)
        session.execute(
            update(WarehouseProject)
            .where(
                WarehouseProject.warehouse_id == warehouse.id,
                WarehouseProject.is_default.is_(True),
            )
            .values(is_default=False)
        )
        warehouse.archived_at = datetime.now(timezone.utc)
        warehouse.row_version += 1
        session.flush()
        write_audit_event(
            session,
            entity_type="warehouse",
            entity_id=warehouse.id,
            action="archive",
            before=before,
            after=warehouse_snapshot(session, warehouse),
            correlation_id=correlation_id,
        )
        session.commit()
        return warehouse
    except Exception:
        session.rollback()
        raise


def require_document(
    session: Session, document_id: UUID, *, for_update: bool = False
) -> InventoryDocument:
    document = repository.get_document(session, document_id, for_update=for_update)
    if document is None:
        raise DomainError(
            "INVENTORY_DOCUMENT_NOT_FOUND",
            "Documento de inventario no encontrado.",
            status_code=404,
        )
    return document


def _require_draft(document: InventoryDocument) -> None:
    if document.status != "draft":
        raise DomainError(
            "INVENTORY_DOCUMENT_IMMUTABLE",
            "Un documento publicado no se puede modificar.",
            status_code=409,
        )


def _create_document(
    session: Session, data: InventoryDocumentCreate, correlation_id: UUID
) -> InventoryDocument:
    if data.project_id is not None and session.get(Project, data.project_id) is None:
        raise DomainError(
            "PROJECT_NOT_FOUND", "Proyecto no encontrado.", status_code=404, field="project_id"
        )
    document = InventoryDocument(
        display_number=next_number(session, "inventory_document"),
        status="draft",
        **data.model_dump(),
    )
    session.add(document)
    session.flush()
    write_audit_event(
        session,
        entity_type="inventory_document",
        entity_id=document.id,
        action="create",
        before=None,
        after=document_snapshot(session, document),
        correlation_id=correlation_id,
    )
    return document


def create_document(
    session: Session, data: InventoryDocumentCreate, correlation_id: UUID
) -> InventoryDocument:
    try:
        document = _create_document(session, data, correlation_id)
        session.commit()
        return document
    except Exception:
        session.rollback()
        raise


def create_document_with_movements(
    session: Session,
    data: InventoryDocumentWithMovementsCreate,
    correlation_id: UUID,
) -> InventoryDocument:
    try:
        document = _create_document(session, data.document, correlation_id)
        repository.lock_warehouses(
            session, {movement.warehouse_id for movement in data.movements}
        )
        for movement_data in data.movements:
            _add_movement(session, document.id, movement_data, correlation_id)
        session.commit()
        return document
    except Exception:
        session.rollback()
        raise


def update_document(
    session: Session,
    document_id: UUID,
    data: InventoryDocumentUpdate,
    correlation_id: UUID,
) -> InventoryDocument:
    document = require_document(session, document_id, for_update=True)
    _require_draft(document)
    updates = data.model_dump(exclude_unset=True)
    if "project_id" in updates and updates["project_id"] is not None:
        if session.get(Project, updates["project_id"]) is None:
            raise DomainError(
                "PROJECT_NOT_FOUND",
                "Proyecto no encontrado.",
                status_code=404,
                field="project_id",
            )
    if "project_id" in updates:
        _validate_budget_links(session, document, updates["project_id"])
    before = document_snapshot(session, document)
    for field, value in updates.items():
        setattr(document, field, value)
    document.row_version += 1
    session.flush()
    write_audit_event(
        session,
        entity_type="inventory_document",
        entity_id=document.id,
        action="update",
        before=before,
        after=document_snapshot(session, document),
        correlation_id=correlation_id,
    )
    session.commit()
    return document


def _add_movement(
    session: Session,
    document_id: UUID,
    data: InventoryMovementCreate,
    correlation_id: UUID,
) -> InventoryMovement:
    document = require_document(session, document_id, for_update=True)
    _require_draft(document)
    require_warehouse(session, data.warehouse_id, for_update=True)
    resource = session.get(Resource, data.resource_id)
    if resource is None:
        raise DomainError(
            "RESOURCE_NOT_FOUND", "Recurso no encontrado.", status_code=404, field="resource_id"
        )
    if resource.inventory_policy == "non_stock":
        raise DomainError(
            "INVENTORY_RESOURCE_NON_STOCK",
            "El recurso seleccionado no es almacenable.",
            field="resource_id",
        )
    if data.budget_item_id is not None:
        budget_project_id = session.scalar(
            select(Budget.project_id)
            .join(BudgetSection, BudgetSection.budget_id == Budget.id)
            .join(BudgetItem, BudgetItem.section_id == BudgetSection.id)
            .where(BudgetItem.id == data.budget_item_id)
        )
        if budget_project_id is None:
            raise DomainError(
                "BUDGET_ITEM_NOT_FOUND",
                "Partida presupuestaria no encontrada.",
                status_code=404,
                field="budget_item_id",
            )
        if (
            document.document_type != "consumption"
            or document.project_id is None
            or budget_project_id != document.project_id
        ):
            raise DomainError(
                "INVENTORY_BUDGET_ITEM_INVALID",
                "La partida debe pertenecer al proyecto de este consumo.",
                field="budget_item_id",
            )
    total_cost_cents = (
        movement_total_cents(data.unit_cost_cents, data.quantity_delta)
        if data.unit_cost_cents is not None
        else None
    )
    movement = InventoryMovement(
        document_id=document.id,
        total_cost_cents=total_cost_cents,
        **data.model_dump(),
    )
    session.add(movement)
    document.row_version += 1
    session.flush()
    write_audit_event(
        session,
        entity_type="inventory_document",
        entity_id=document.id,
        action="add_movement",
        before=None,
        after=_movement_snapshot(movement),
        correlation_id=correlation_id,
    )
    return movement


def add_movement(
    session: Session,
    document_id: UUID,
    data: InventoryMovementCreate,
    correlation_id: UUID,
) -> InventoryMovement:
    try:
        movement = _add_movement(session, document_id, data, correlation_id)
        session.commit()
        return movement
    except Exception:
        session.rollback()
        raise


def delete_movement(
    session: Session,
    document_id: UUID,
    movement_id: UUID,
    correlation_id: UUID,
) -> None:
    document = require_document(session, document_id, for_update=True)
    _require_draft(document)
    movement = repository.get_movement(session, document_id, movement_id)
    if movement is None:
        raise DomainError(
            "INVENTORY_MOVEMENT_NOT_FOUND",
            "Movimiento de inventario no encontrado.",
            status_code=404,
        )
    before = _movement_snapshot(movement)
    session.delete(movement)
    document.row_version += 1
    session.flush()
    write_audit_event(
        session,
        entity_type="inventory_document",
        entity_id=document.id,
        action="delete_movement",
        before=before,
        after=None,
        correlation_id=correlation_id,
    )
    session.commit()


def _shape_error(message: str) -> None:
    raise DomainError("INVENTORY_DOCUMENT_SHAPE_INVALID", message, field="movements")


def _validate_budget_links(
    session: Session,
    document: InventoryDocument,
    project_id: UUID | None,
) -> None:
    linked_projects = list(
        session.scalars(
            select(Budget.project_id)
            .join(BudgetSection, BudgetSection.budget_id == Budget.id)
            .join(BudgetItem, BudgetItem.section_id == BudgetSection.id)
            .join(
                InventoryMovement,
                InventoryMovement.budget_item_id == BudgetItem.id,
            )
            .where(
                InventoryMovement.document_id == document.id,
                InventoryMovement.budget_item_id.is_not(None),
            )
        ).all()
    )
    if linked_projects and (
        document.document_type not in ("consumption", "reversal")
        or project_id is None
        or any(linked_project != project_id for linked_project in linked_projects)
    ):
        raise DomainError(
            "INVENTORY_BUDGET_ITEM_INVALID",
            "Cada partida debe pertenecer al proyecto de este consumo.",
            field="budget_item_id",
        )


def _validate_document_shape(
    session: Session,
    document: InventoryDocument,
    movements: list[InventoryMovement],
) -> None:
    if not movements:
        _shape_error("Agrega al menos un movimiento antes de publicar.")
    if document.document_type in ("adjustment_in", "adjustment_out") and not (
        document.reason and document.reason.strip()
    ):
        raise DomainError(
            "INVENTORY_ADJUSTMENT_REASON_REQUIRED",
            "Explica el motivo del ajuste antes de publicarlo.",
            field="reason",
        )
    deltas = [movement.quantity_delta for movement in movements]
    if document.document_type in ("receipt", "adjustment_in"):
        if any(delta <= 0 for delta in deltas):
            _shape_error("Las entradas deben tener cantidades positivas.")
        return
    if document.document_type in ("consumption", "adjustment_out"):
        if any(delta >= 0 for delta in deltas):
            _shape_error("Las salidas deben tener cantidades negativas.")
        return
    if document.document_type in ("transfer", "return"):
        by_resource: dict[UUID, list[InventoryMovement]] = defaultdict(list)
        for movement in movements:
            by_resource[movement.resource_id].append(movement)
        for resource_movements in by_resource.values():
            if (
                len(resource_movements) != 2
                or len({movement.warehouse_id for movement in resource_movements}) != 2
                or sum(
                    (movement.quantity_delta for movement in resource_movements),
                    Decimal("0"),
                )
                != 0
                or {movement.quantity_delta > 0 for movement in resource_movements}
                != {True, False}
            ):
                _shape_error(
                    "Cada recurso debe salir de una bodega y entrar en otra por la misma cantidad."
                )
        return
    if document.document_type == "reversal":
        source = repository.get_document(session, document.reverses_document_id)
        if source is None:
            _shape_error("La reversiÃ³n debe referirse a un documento publicado.")
        source_rows = Counter(
            (
                movement.warehouse_id,
                movement.resource_id,
                movement.budget_item_id,
                movement.quantity_delta,
                movement.unit_cost_cents,
            )
            for movement in repository.list_movements(session, source.id)
        )
        reversal_rows = Counter(
            (
                movement.warehouse_id,
                movement.resource_id,
                movement.budget_item_id,
                -movement.quantity_delta,
                movement.unit_cost_cents,
            )
            for movement in movements
        )
        if source_rows != reversal_rows:
            _shape_error("La reversiÃ³n no coincide con el documento original.")


def _post_document(
    session: Session,
    document_id: UUID,
    correlation_id: UUID,
    *,
    commit: bool,
) -> InventoryDocument:
    preliminary = require_document(session, document_id, for_update=True)
    _require_draft(preliminary)
    preliminary_movements = repository.list_movements(session, document_id)
    locked_warehouses = repository.lock_warehouses(
        session, {movement.warehouse_id for movement in preliminary_movements}
    )
    if any(warehouse.archived_at is not None for warehouse in locked_warehouses):
        raise DomainError(
            "INVENTORY_WAREHOUSE_ARCHIVED",
            "No se puede publicar sobre una bodega archivada.",
            status_code=409,
            field="warehouse_id",
        )
    resources = repository.lock_resources(
        session, {movement.resource_id for movement in preliminary_movements}
    )
    if any(resource.archived_at is not None for resource in resources):
        raise DomainError(
            "INVENTORY_RESOURCE_ARCHIVED",
            "No se puede publicar con un recurso archivado.",
            status_code=409,
            field="resource_id",
        )
    document = require_document(session, document_id, for_update=True)
    _require_draft(document)
    movements = repository.list_movements(session, document.id)
    if any(resource.inventory_policy == "non_stock" for resource in resources):
        raise DomainError(
            "INVENTORY_RESOURCE_NON_STOCK",
            "Uno de los recursos del documento ya no es almacenable.",
            field="resource_id",
        )
    _validate_budget_links(session, document, document.project_id)
    _validate_document_shape(session, document, movements)

    changes: dict[tuple[UUID, UUID], Decimal] = defaultdict(lambda: Decimal("0"))
    for movement in movements:
        changes[(movement.warehouse_id, movement.resource_id)] += movement.quantity_delta
    for (warehouse_id, resource_id), delta in changes.items():
        resulting = repository.published_balance(session, warehouse_id, resource_id) + delta
        if resulting < 0:
            raise DomainError(
                "INVENTORY_INSUFFICIENT_STOCK",
                "La publicación dejaría existencias negativas.",
                status_code=409,
                field="movements",
            )

    if document.document_type in ("receipt", "adjustment_in"):
        if any(movement.unit_cost_cents is None for movement in movements):
            raise DomainError(
                "INVENTORY_COST_REQUIRED",
                "Ingresa el costo unitario antes de publicar la entrada.",
                status_code=409,
                field="movements",
            )
    elif document.document_type in ("consumption", "adjustment_out"):
        for movement in movements:
            if movement.unit_cost_cents is None:
                unit_cost = repository.weighted_average_unit_cost(
                    session,
                    movement.warehouse_id,
                    movement.resource_id,
                    exclude_document_id=document.id,
                )
                if unit_cost is None:
                    raise DomainError(
                        "INVENTORY_COST_UNAVAILABLE",
                        "No existe un costo publicado para valorar esta salida.",
                        status_code=409,
                        field="movements",
                    )
                movement.unit_cost_cents = unit_cost
            movement.total_cost_cents = movement_total_cents(
                movement.unit_cost_cents, movement.quantity_delta
            )
    elif document.document_type in ("transfer", "return"):
        by_resource: dict[UUID, list[InventoryMovement]] = defaultdict(list)
        for movement in movements:
            by_resource[movement.resource_id].append(movement)
        for resource_movements in by_resource.values():
            source = next(movement for movement in resource_movements if movement.quantity_delta < 0)
            unit_cost = source.unit_cost_cents or repository.weighted_average_unit_cost(
                session,
                source.warehouse_id,
                source.resource_id,
                exclude_document_id=document.id,
            )
            if unit_cost is None:
                raise DomainError(
                    "INVENTORY_COST_UNAVAILABLE",
                    "No existe un costo publicado para valorar el traslado.",
                    status_code=409,
                    field="movements",
                )
            for movement in resource_movements:
                movement.unit_cost_cents = unit_cost
                movement.total_cost_cents = movement_total_cents(
                    unit_cost, movement.quantity_delta
                )
    session.flush()

    before = document_snapshot(session, document)
    document.status = "posted"
    document.posted_at = datetime.now(timezone.utc)
    document.row_version += 1
    session.flush()
    write_audit_event(
        session,
        entity_type="inventory_document",
        entity_id=document.id,
        action="post",
        before=before,
        after=document_snapshot(session, document),
        correlation_id=correlation_id,
    )
    if commit:
        session.commit()
    return document


def post_document(
    session: Session, document_id: UUID, correlation_id: UUID
) -> InventoryDocument:
    try:
        return _post_document(session, document_id, correlation_id, commit=True)
    except Exception:
        session.rollback()
        raise


def reverse_document(
    session: Session,
    document_id: UUID,
    reason: str,
    correlation_id: UUID,
) -> InventoryDocument:
    try:
        original = repository.get_document(session, document_id, for_update=True)
        if original is None:
            raise DomainError(
                "INVENTORY_DOCUMENT_NOT_FOUND",
                "Documento de inventario no encontrado.",
                status_code=404,
            )
        if original.status != "posted":
            raise DomainError(
                "INVENTORY_REVERSAL_INVALID",
                "Solo se puede revertir un documento publicado una vez.",
                status_code=409,
            )
        original_movements = repository.list_movements(session, original.id)
        reversal = InventoryDocument(
            display_number=next_number(session, "inventory_document"),
            document_type="reversal",
            status="draft",
            project_id=original.project_id,
            occurred_on=original.occurred_on,
            reference=f"REV-{original.display_number}",
            responsible=original.responsible,
            reason=reason,
            reverses_document_id=original.id,
        )
        session.add(reversal)
        session.flush()
        for movement in original_movements:
            session.add(
                InventoryMovement(
                    document_id=reversal.id,
                    warehouse_id=movement.warehouse_id,
                    resource_id=movement.resource_id,
                    budget_item_id=movement.budget_item_id,
                    quantity_delta=-movement.quantity_delta,
                    unit_cost_cents=movement.unit_cost_cents,
                    total_cost_cents=movement.total_cost_cents,
                    notes=movement.notes,
                    sort_order=movement.sort_order,
                )
            )
        session.flush()
        write_audit_event(
            session,
            entity_type="inventory_document",
            entity_id=reversal.id,
            action="create",
            before=None,
            after=document_snapshot(session, reversal),
            correlation_id=correlation_id,
            reason=reason,
        )
        _post_document(session, reversal.id, correlation_id, commit=False)
        before = document_snapshot(session, original)
        original.status = "reversed"
        original.row_version += 1
        session.flush()
        write_audit_event(
            session,
            entity_type="inventory_document",
            entity_id=original.id,
            action="reverse",
            before=before,
            after=document_snapshot(session, original),
            correlation_id=correlation_id,
            reason=reason,
        )
        session.commit()
        return reversal
    except Exception:
        session.rollback()
        raise


def list_balances(
    session: Session,
    *,
    project_id: UUID | None = None,
    warehouse_id: UUID | None = None,
    resource_id: UUID | None = None,
) -> list[dict]:
    return repository.list_balances(
        session,
        project_id=project_id,
        warehouse_id=warehouse_id,
        resource_id=resource_id,
    )
