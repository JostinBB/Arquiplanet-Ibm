from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.apus.models import ApuComponent, ApuVersion
from app.core.audit import write_audit_event
from app.core.codes import next_code, next_number, reconcile_code
from app.core.errors import DomainError
from app.inventory import repository as inventory_repository
from app.projects import repository as project_repository
from app.resources import repository
from app.resources.models import DEFAULT_INVENTORY_POLICIES, Resource, ResourcePrice
from app.resources.schemas import (
    ResourceCreate,
    ResourcePriceCreate,
    ResourcePriceRead,
    ResourceRead,
    ResourceUpdate,
)
from app.locations.models import Canton, Country, Parish, Province


RESOURCE_CODE_PREFIXES = {
    "material": "MAT",
    "labor": "MO",
    "equipment": "EQ",
    "transport": "TR",
    "auxiliary": "AUX",
}

def _resource_snapshot(resource: Resource) -> dict:
    return ResourceRead.model_validate(resource).model_dump(mode="json")


def require_resource(
    session: Session,
    resource_id: UUID,
    *,
    include_archived: bool = False,
    for_update: bool = False,
) -> Resource:
    resource = repository.get_resource(
        session,
        resource_id,
        include_archived=include_archived,
        for_update=for_update,
    )
    if not resource:
        raise DomainError("RESOURCE_NOT_FOUND", "Recurso no encontrado.", status_code=404)
    return resource


def create_resource(session: Session, data: ResourceCreate, correlation_id: UUID) -> Resource:
    prefix = RESOURCE_CODE_PREFIXES[data.category]
    namespace = f"resource:{data.category}"
    if data.code and repository.get_resource_by_code(session, data.code):
        raise DomainError(
            "RESOURCE_CODE_EXISTS",
            "Ya existe un recurso con ese código.",
            status_code=409,
            field="code",
        )
    if not project_repository.get_unit(session, data.unit_id):
        raise DomainError("UNIT_NOT_FOUND", "Unidad no encontrada.", status_code=404, field="unit_id")
    if data.code:
        code = data.code
        reconcile_code(session, namespace, prefix, code)
    else:
        code = next_code(session, namespace, prefix)
        while repository.get_resource_by_code(session, code):
            code = next_code(session, namespace, prefix)
    resource_payload = data.model_dump()
    resource_payload["code"] = code
    resource_payload["display_number"] = next_number(session, "resource")
    resource_payload["inventory_policy"] = (
        data.inventory_policy or DEFAULT_INVENTORY_POLICIES[data.category]
    )
    resource = Resource(**resource_payload)
    session.add(resource)
    session.flush()
    write_audit_event(
        session,
        entity_type="resource",
        entity_id=resource.id,
        action="create",
        before=None,
        after=_resource_snapshot(resource),
        correlation_id=correlation_id,
    )
    session.commit()
    return resource


def update_resource(
    session: Session,
    resource_id: UUID,
    data: ResourceUpdate,
    correlation_id: UUID,
) -> Resource:
    resource = require_resource(session, resource_id, for_update=True)
    before = _resource_snapshot(resource)
    updates = data.model_dump(exclude_unset=True)
    if (
        "inventory_policy" in updates
        and updates["inventory_policy"] != resource.inventory_policy
        and inventory_repository.resource_has_published_movements(session, resource.id)
    ):
        raise DomainError(
            "RESOURCE_INVENTORY_POSTED",
            "La polÃ­tica de inventario no se puede modificar con movimientos publicados.",
            status_code=409,
            field="inventory_policy",
        )
    technical_fields = {"code", "name", "category", "unit_id"}
    changes_technical_identity = any(
        field in updates and updates[field] != getattr(resource, field)
        for field in technical_fields
    )
    published_reference = session.scalar(
        select(ApuComponent.id)
        .join(ApuVersion, ApuVersion.id == ApuComponent.apu_version_id)
        .where(ApuComponent.resource_id == resource.id, ApuVersion.status == "published")
        .limit(1)
    )
    if changes_technical_identity and published_reference:
        raise DomainError(
            "RESOURCE_PUBLISHED_REFERENCE",
            "La identidad técnica de un recurso publicado no se puede modificar.",
            status_code=409,
        )
    if code := updates.get("code"):
        existing = repository.get_resource_by_code(session, code)
        if existing and existing.id != resource.id:
            raise DomainError(
                "RESOURCE_CODE_EXISTS",
                "Ya existe un recurso con ese código.",
                status_code=409,
                field="code",
            )
    if unit_id := updates.get("unit_id"):
        if not project_repository.get_unit(session, unit_id):
            raise DomainError("UNIT_NOT_FOUND", "Unidad no encontrada.", status_code=404)
    for field, value in updates.items():
        setattr(resource, field, value)
    session.flush()
    write_audit_event(
        session,
        entity_type="resource",
        entity_id=resource.id,
        action="update",
        before=before,
        after=_resource_snapshot(resource),
        correlation_id=correlation_id,
    )
    session.commit()
    return resource


def archive_resource(session: Session, resource_id: UUID, correlation_id: UUID) -> Resource:
    try:
        resource = require_resource(session, resource_id, for_update=True)
        if inventory_repository.resource_has_nonzero_published_balance(
            session, resource.id
        ):
            raise DomainError(
                "RESOURCE_HAS_STOCK",
                "No se puede archivar el recurso mientras tenga existencias publicadas.",
                status_code=409,
            )
        before = _resource_snapshot(resource)
        resource.archived_at = datetime.now(timezone.utc)
        session.flush()
        write_audit_event(
            session,
            entity_type="resource",
            entity_id=resource.id,
            action="archive",
            before=before,
            after=_resource_snapshot(resource),
            correlation_id=correlation_id,
        )
        session.commit()
        return resource
    except Exception:
        session.rollback()
        raise


def add_price(
    session: Session,
    resource_id: UUID,
    data: ResourcePriceCreate,
    correlation_id: UUID,
) -> ResourcePrice:
    require_resource(session, resource_id)
    for model, value, field in (
        (Country, data.country_id, "country_id"),
        (Province, data.province_id, "province_id"),
        (Canton, data.canton_id, "canton_id"),
        (Parish, data.parish_id, "parish_id"),
    ):
        if value is not None and session.get(model, value) is None:
            raise DomainError("PRICE_LOCATION_NOT_FOUND", "Selecciona una ubicación válida.", status_code=422, field=field)
    price = ResourcePrice(resource_id=resource_id, **data.model_dump())
    session.add(price)
    session.flush()
    write_audit_event(
        session,
        entity_type="resource_price",
        entity_id=price.id,
        action="create",
        before=None,
        after=ResourcePriceRead.model_validate(price).model_dump(mode="json"),
        correlation_id=correlation_id,
    )
    session.commit()
    return price


def suggest_prices(session: Session, resource_id: UUID, project_id: UUID) -> list[ResourcePrice]:
    require_resource(session, resource_id)
    project = project_repository.get_project(session, project_id)
    if not project:
        raise DomainError("PROJECT_NOT_FOUND", "Proyecto no encontrado.", status_code=404)
    prices = repository.valid_prices(session, resource_id, project.base_date)

    def rank(price: ResourcePrice) -> tuple[int, int]:
        price_canton_id = price.canton_id or (price.parish_ref.canton_id if price.parish_ref else None)
        price_province_id = price.province_id
        if price.canton_ref:
            price_province_id = price.canton_ref.province_id
        elif price.parish_ref:
            price_province_id = price.parish_ref.canton.province_id
        price_country_id = price.country_id
        if price.province_ref:
            price_country_id = price.province_ref.country_id
        elif price.canton_ref:
            price_country_id = price.canton_ref.province.country_id
        elif price.parish_ref:
            price_country_id = price.parish_ref.canton.province.country_id
        if price_canton_id == project.canton_id:
            location = 0
        elif price_province_id == project.canton_ref.province_id:
            location = 1
        elif price_country_id == project.canton_ref.province.country_id:
            location = 2
        else:
            location = 3
        return location, -price.captured_at.toordinal()

    return sorted(prices, key=rank)
