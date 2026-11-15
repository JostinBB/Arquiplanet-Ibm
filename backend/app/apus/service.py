from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.apus import repository
from app.apus.models import Apu, ApuComponent, ApuVersion
from app.apus.schemas import (
    ApuCopyRequest,
    ApuComponentCreate,
    ApuComponentRead,
    ApuCreate,
    ApuDetail,
    ApuVersionRead,
    DuplicateRequest,
    PublishRequest,
    VersionUpdate,
)
from app.core.audit import write_audit_event
from app.core.catalogs import WORK_CLASSIFICATIONS, work_classification
from app.core.codes import next_code, next_number, reconcile_code
from app.core.errors import DomainError
from app.costs.calculator import component_total, effective_coefficient, percentage_total
from app.costs.money import require_safe_cents
from app.projects import repository as project_repository
from app.resources import repository as resource_repository


def _version_snapshot(version: ApuVersion) -> dict:
    return ApuVersionRead.model_validate(version).model_dump(mode="json")


def _component_snapshot(component: ApuComponent) -> dict:
    return ApuComponentRead.model_validate(component).model_dump(mode="json")


def require_apu(session: Session, apu_id: UUID, *, for_update: bool = False) -> Apu:
    apu = repository.get_apu(session, apu_id, for_update=for_update)
    if not apu:
        raise DomainError("APU_NOT_FOUND", "APU no encontrado.", status_code=404)
    return apu


def require_version(
    session: Session,
    apu_id: UUID,
    version_id: UUID,
    *,
    for_update: bool = False,
) -> ApuVersion:
    version = repository.get_version(session, apu_id, version_id, for_update=for_update)
    if not version:
        raise DomainError("APU_VERSION_NOT_FOUND", "Versión de APU no encontrada.", status_code=404)
    return version


def require_editable(version: ApuVersion, expected_version: int) -> None:
    if version.status != "draft":
        raise DomainError(
            "APU_VERSION_IMMUTABLE",
            "Las versiones publicadas no se pueden modificar.",
            status_code=409,
        )
    if version.row_version != expected_version:
        raise DomainError(
            "APU_VERSION_CONFLICT",
            "La versión fue modificada por otra operación.",
            status_code=409,
        )


def ensure_price_valid(price, base_date) -> None:
    if price.valid_from > base_date or (price.valid_to is not None and price.valid_to < base_date):
        raise DomainError(
            "RESOURCE_PRICE_NOT_VALID",
            "El precio no está vigente en la fecha base del APU.",
            status_code=422,
            field="resource_price_id",
        )


def recalculate_version(version: ApuVersion) -> int:
    for component in version.components:
        component.subtotal_cents = component_total(
            component.unit_price_cents,
            component.consumption_coefficient,
            component.waste_rate,
        )
    version.direct_cost_cents = sum(item.subtotal_cents for item in version.components)
    require_safe_cents(costo_directo=version.direct_cost_cents)
    indirect_cost_cents = percentage_total(version.direct_cost_cents, version.indirect_rate)
    require_safe_cents(otros_indirectos=version.other_indirect_cents)
    version.unit_price_cents = (
        version.direct_cost_cents + indirect_cost_cents + version.other_indirect_cents
    )
    require_safe_cents(precio_unitario=version.unit_price_cents)
    return version.unit_price_cents


def create_apu(session: Session, data: ApuCreate, correlation_id: UUID) -> Apu:
    prefix = WORK_CLASSIFICATIONS[data.classification][1]
    namespace = f"apu:{data.classification}"
    if data.code and repository.get_apu_by_code(session, data.code):
        raise DomainError("APU_CODE_EXISTS", "Ya existe un APU con ese código.", status_code=409, field="code")
    if not project_repository.get_unit(session, data.output_unit_id):
        raise DomainError("UNIT_NOT_FOUND", "Unidad no encontrada.", status_code=404, field="output_unit_id")
    if data.scope == "project" and not project_repository.get_project(session, data.project_id):
        raise DomainError("PROJECT_NOT_FOUND", "Proyecto no encontrado.", status_code=404, field="project_id")
    if data.code:
        code = data.code
        reconcile_code(session, namespace, prefix, code)
    else:
        code = next_code(session, namespace, prefix)
        while repository.get_apu_by_code(session, code):
            code = next_code(session, namespace, prefix)
    apu = Apu(
        code=code,
        display_number=next_number(
            session, "apu:general" if data.scope == "general" else f"apu:project:{data.project_id}"
        ),
        name=data.name,
        description=data.description,
        output_unit_id=data.output_unit_id,
        scope=data.scope,
        project_id=data.project_id,
        classification=data.classification,
        work_classification_id=work_classification(session, data.classification).id,
    )
    version = ApuVersion(
        apu=apu,
        version_number=1,
        status="draft",
        base_date=data.base_date,
    )
    session.add_all([apu, version])
    session.flush()
    write_audit_event(
        session,
        entity_type="apu",
        entity_id=apu.id,
        action="create",
        before=None,
        after=ApuDetail.model_validate(apu).model_dump(mode="json"),
        correlation_id=correlation_id,
    )
    write_audit_event(
        session,
        entity_type="apu_version",
        entity_id=version.id,
        action="create",
        before=None,
        after=_version_snapshot(version),
        correlation_id=correlation_id,
    )
    session.commit()
    return apu


def copy_to_project(
    session: Session,
    data: ApuCopyRequest,
    correlation_id: UUID,
) -> list[Apu]:
    if not project_repository.get_project(session, data.target_project_id):
        raise DomainError("PROJECT_NOT_FOUND", "Proyecto no encontrado.", status_code=404, field="target_project_id")

    sources: list[tuple[Apu, ApuVersion]] = []
    for source_apu_id in data.source_apu_ids:
        source = repository.get_apu(session, source_apu_id)
        if not source:
            raise DomainError("APU_NOT_FOUND", "APU no encontrado.", status_code=404, field="source_apu_ids")
        version = repository.latest_published_version(session, source.id)
        if not version:
            raise DomainError(
                "APU_COPY_BLOCKED",
                "Solo se pueden copiar APUs con una versi\u00f3n publicada.",
                status_code=409,
                field="source_apu_ids",
            )
        if source.classification is None:
            raise DomainError(
                "APU_CLASSIFICATION_REQUIRED",
                "El APU de origen requiere una clasificaci\u00f3n oficial.",
                status_code=422,
                field="source_apu_ids",
            )
        sources.append((source, version))

    copies: list[Apu] = []
    for source, source_version in sources:
        prefix = WORK_CLASSIFICATIONS[source.classification][1]
        code = next_code(session, f"apu:{source.classification}", prefix)
        while repository.get_apu_by_code(session, code):
            code = next_code(session, f"apu:{source.classification}", prefix)
        copy = Apu(
            code=code,
            display_number=next_number(session, f"apu:project:{data.target_project_id}"),
            name=source.name,
            description=source.description,
            output_unit_id=source.output_unit_id,
            scope="project",
            project_id=data.target_project_id,
            source_apu_id=source.id,
            classification=source.classification,
            work_classification_id=(
                source.work_classification_id
                or work_classification(session, source.classification).id
            ),
            status="draft",
        )
        version = ApuVersion(
            apu=copy,
            version_number=1,
            status="draft",
            base_date=source_version.base_date,
            direct_cost_cents=source_version.direct_cost_cents,
            indirect_rate=source_version.indirect_rate,
            other_indirect_cents=source_version.other_indirect_cents,
            unit_price_cents=source_version.unit_price_cents,
            notes=source_version.notes,
        )
        session.add_all([copy, version])
        session.flush()
        copied_components: list[ApuComponent] = []
        for original in source_version.components:
            component = ApuComponent(
                apu_version_id=version.id,
                resource_id=original.resource_id,
                resource_price_id=original.resource_price_id,
                input_quantity=original.input_quantity,
                consumption_coefficient=original.consumption_coefficient,
                waste_rate=original.waste_rate,
                performance=original.performance,
                sort_order=original.sort_order,
                unit_price_cents=original.unit_price_cents,
                subtotal_cents=original.subtotal_cents,
            )
            session.add(component)
            copied_components.append(component)
        session.flush()
        session.refresh(version)
        write_audit_event(
            session,
            entity_type="apu",
            entity_id=copy.id,
            action="copy",
            before=None,
            after=ApuDetail.model_validate(copy).model_dump(mode="json"),
            correlation_id=correlation_id,
        )
        write_audit_event(
            session,
            entity_type="apu_version",
            entity_id=version.id,
            action="copy",
            before=None,
            after=_version_snapshot(version),
            correlation_id=correlation_id,
        )
        for component in copied_components:
            write_audit_event(
                session,
                entity_type="apu_component",
                entity_id=component.id,
                action="copy",
                before=None,
                after=_component_snapshot(component),
                correlation_id=correlation_id,
            )
        copies.append(copy)
    session.commit()
    return copies


def add_component(
    session: Session,
    apu_id: UUID,
    version_id: UUID,
    data: ApuComponentCreate,
    correlation_id: UUID,
) -> Apu:
    apu = require_apu(session, apu_id)
    version = require_version(session, apu_id, version_id, for_update=True)
    require_editable(version, data.row_version)
    before = _version_snapshot(version)
    resource = resource_repository.get_resource(session, data.resource_id)
    price = session.get(resource_repository.ResourcePrice, data.resource_price_id)
    if not resource:
        raise DomainError("RESOURCE_NOT_FOUND", "Recurso no encontrado.", status_code=404)
    if not price or price.resource_id != resource.id:
        raise DomainError(
            "RESOURCE_PRICE_MISMATCH",
            "El precio seleccionado no pertenece al recurso.",
            status_code=422,
            field="resource_price_id",
        )
    ensure_price_valid(price, version.base_date)
    input_quantity = data.input_quantity
    if input_quantity is not None:
        try:
            consumption_coefficient = effective_coefficient(
                resource.category,
                input_quantity,
                data.performance,
            )
        except ValueError as error:
            raise DomainError(
                "APU_COMPONENT_INVALID",
                str(error),
                status_code=422,
                field="performance",
            ) from error
    else:
        consumption_coefficient = data.consumption_coefficient
        input_quantity = consumption_coefficient
    component = ApuComponent(
        version=version,
        resource_id=resource.id,
        resource_price_id=price.id,
        input_quantity=input_quantity,
        consumption_coefficient=consumption_coefficient,
        waste_rate=data.waste_rate,
        performance=data.performance,
        sort_order=data.sort_order,
        unit_price_cents=price.amount_cents,
    )
    session.add(component)
    version.row_version += 1
    recalculate_version(version)
    session.flush()
    write_audit_event(
        session,
        entity_type="apu_component",
        entity_id=component.id,
        action="create",
        before=None,
        after=_component_snapshot(component),
        correlation_id=correlation_id,
    )
    write_audit_event(
        session,
        entity_type="apu_version",
        entity_id=version.id,
        action="update",
        before=before,
        after=_version_snapshot(version),
        correlation_id=correlation_id,
    )
    session.commit()
    return apu


def recalculate(
    session: Session,
    apu_id: UUID,
    version_id: UUID,
    expected_version: int,
    correlation_id: UUID,
) -> ApuVersion:
    version = require_version(session, apu_id, version_id, for_update=True)
    require_editable(version, expected_version)
    before = _version_snapshot(version)
    recalculate_version(version)
    version.row_version += 1
    session.flush()
    write_audit_event(
        session,
        entity_type="apu_version",
        entity_id=version.id,
        action="recalculate",
        before=before,
        after=_version_snapshot(version),
        correlation_id=correlation_id,
    )
    session.commit()
    return version


def update_version(
    session: Session,
    apu_id: UUID,
    version_id: UUID,
    data: VersionUpdate,
    correlation_id: UUID,
) -> ApuVersion:
    version = require_version(session, apu_id, version_id, for_update=True)
    require_editable(version, data.row_version)
    before = _version_snapshot(version)
    if "notes" in data.model_fields_set:
        version.notes = data.notes
    if data.indirect_rate is not None:
        version.indirect_rate = data.indirect_rate
    if data.other_indirect_cents is not None:
        version.other_indirect_cents = data.other_indirect_cents
    recalculate_version(version)
    version.row_version += 1
    session.flush()
    write_audit_event(
        session,
        entity_type="apu_version",
        entity_id=version.id,
        action="update",
        before=before,
        after=_version_snapshot(version),
        correlation_id=correlation_id,
    )
    session.commit()
    return version


def publish(
    session: Session,
    apu_id: UUID,
    version_id: UUID,
    data: PublishRequest,
    correlation_id: UUID,
) -> ApuVersion:
    apu = require_apu(session, apu_id, for_update=True)
    version = require_version(session, apu_id, version_id, for_update=True)
    require_editable(version, data.row_version)
    if not version.components:
        raise DomainError(
            "PUBLISHING_BLOCKED",
            "Agrega al menos un componente antes de publicar.",
            field="components",
        )
    for component in version.components:
        price = session.get(resource_repository.ResourcePrice, component.resource_price_id)
        ensure_price_valid(price, version.base_date)
    before = _version_snapshot(version)
    recalculate_version(version)
    version.status = "published"
    version.change_reason = data.reason
    version.published_at = datetime.now(timezone.utc)
    version.row_version += 1
    apu.status = "draft" if repository.has_draft_version(session, apu_id) else "published"
    session.flush()
    write_audit_event(
        session,
        entity_type="apu_version",
        entity_id=version.id,
        action="publish",
        before=before,
        after=_version_snapshot(version),
        reason=data.reason,
        correlation_id=correlation_id,
    )
    session.commit()
    return version


def duplicate(
    session: Session,
    apu_id: UUID,
    version_id: UUID,
    data: DuplicateRequest,
    correlation_id: UUID,
) -> ApuVersion:
    apu = require_apu(session, apu_id, for_update=True)
    source = require_version(session, apu_id, version_id)
    if source.status != "published":
        raise DomainError("APU_DUPLICATION_BLOCKED", "Solo se duplican versiones publicadas.", status_code=409)
    if repository.has_draft_version(session, apu_id):
        raise DomainError(
            "APU_DRAFT_EXISTS",
            "El APU ya tiene una versión borrador.",
            status_code=409,
        )
    draft = ApuVersion(
        apu_id=apu_id,
        version_number=repository.next_version_number(session, apu_id),
        status="draft",
        base_date=source.base_date,
        direct_cost_cents=source.direct_cost_cents,
        indirect_rate=source.indirect_rate,
        other_indirect_cents=source.other_indirect_cents,
        unit_price_cents=source.unit_price_cents,
        notes=source.notes,
        change_reason=data.reason,
    )
    apu_before = {"status": apu.status}
    apu.status = "draft"
    session.add(draft)
    session.flush()
    for original in source.components:
        session.add(
            ApuComponent(
                apu_version_id=draft.id,
                resource_id=original.resource_id,
                resource_price_id=original.resource_price_id,
                input_quantity=original.input_quantity,
                consumption_coefficient=original.consumption_coefficient,
                waste_rate=original.waste_rate,
                performance=original.performance,
                sort_order=original.sort_order,
                unit_price_cents=original.unit_price_cents,
                subtotal_cents=original.subtotal_cents,
            )
        )
    session.flush()
    session.refresh(draft)
    write_audit_event(
        session,
        entity_type="apu_version",
        entity_id=draft.id,
        action="duplicate",
        before=None,
        after=_version_snapshot(draft),
        reason=data.reason,
        correlation_id=correlation_id,
    )
    write_audit_event(
        session,
        entity_type="apu",
        entity_id=apu.id,
        action="update",
        before=apu_before,
        after={"status": apu.status},
        reason=data.reason or "Nueva versión borrador",
        correlation_id=correlation_id,
    )
    session.commit()
    return draft
