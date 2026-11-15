from collections import defaultdict
from datetime import UTC, datetime
from hashlib import sha256
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.apus.models import Apu, ApuVersion
from app.budgets import export, repository
from app.budgets.models import Budget, BudgetAdjustment, BudgetItem, BudgetSection
from app.budgets.schemas import (
    AdjustmentCreate,
    BudgetCreate,
    BudgetSummary,
    CostTypeTotal,
    ItemCreate,
    ResourceCategoryTotal,
    SectionCreate,
    SectionTotal,
)
from app.core.audit import write_audit_event
from app.core.catalogs import WORK_CLASSIFICATIONS, work_classification
from app.core.errors import DomainError
from app.costs.calculator import item_total, percentage_total
from app.costs.money import require_safe_cents
from app.core.codes import internal_code, next_number, reconcile_code
from app.projects.models import Project
from app.resources.models import Resource


def _get_budget(session: Session, budget_id: UUID, *, lock: bool = False) -> Budget:
    budget = repository.get_budget(session, budget_id, lock=lock)
    if budget is None:
        raise DomainError("BUDGET_NOT_FOUND", "No se encontró el presupuesto.", status_code=404)
    return budget


def _ensure_mutable(budget: Budget, row_version: int) -> None:
    if budget.status == "published":
        raise DomainError(
            "BUDGET_IMMUTABLE",
            "El presupuesto publicado es inmutable; cree una nueva revisión.",
            status_code=409,
        )
    if budget.row_version != row_version:
        raise DomainError(
            "VERSION_CONFLICT",
            "El presupuesto fue modificado por otro proceso.",
            status_code=409,
            field="row_version",
        )


def _snapshot(budget: Budget) -> dict:
    return {
        "status": budget.status,
        "revision_number": budget.revision_number,
        "direct_total_cents": budget.direct_total_cents,
        "adjustment_total_cents": budget.adjustment_total_cents,
        "total_cents": budget.total_cents,
        "row_version": budget.row_version,
    }


def _reload(session: Session, budget_id: UUID) -> Budget:
    session.flush()
    session.expire_all()
    return _get_budget(session, budget_id)


def _recalculate(budget: Budget) -> None:
    direct_total = 0
    for section in budget.sections:
        for item in section.items:
            item.subtotal_cents = item_total(item.unit_price_cents, item.quantity)
            direct_total += item.subtotal_cents
            require_safe_cents(total_directo=direct_total)

    running_total = direct_total
    adjustment_total = 0
    for adjustment in sorted(budget.adjustments, key=lambda value: value.sort_order):
        if adjustment.kind == "fixed":
            amount = adjustment.fixed_cents or 0
        else:
            base_cents = direct_total if adjustment.base == "direct" else running_total
            amount = percentage_total(base_cents, adjustment.rate or 0)
        require_safe_cents(ajuste=amount)
        adjustment.amount_cents = amount
        adjustment_total += amount
        running_total += amount
        require_safe_cents(total_ajustes=adjustment_total, total_acumulado=running_total)

    budget.direct_total_cents = direct_total
    budget.adjustment_total_cents = adjustment_total
    budget.total_cents = direct_total + adjustment_total
    require_safe_cents(total_presupuesto=budget.total_cents)


def create_budget(session: Session, data: BudgetCreate, correlation_id: UUID) -> Budget:
    project = session.get(Project, data.project_id)
    if project is None or project.archived_at is not None:
        raise DomainError("PROJECT_NOT_FOUND", "No se encontró el proyecto.", status_code=404)
    display_number = next_number(session, f"budget:{data.project_id}")
    code = data.code or internal_code("PRES", display_number)
    if data.code:
        reconcile_code(session, f"budget:{data.project_id}", "PRES", data.code)
    if repository.latest_revision(session, project_id=data.project_id, code=code):
        raise DomainError(
            "BUDGET_CODE_EXISTS",
            "Ya existe un presupuesto con este código en el proyecto.",
            status_code=409,
            field="code",
        )
    budget = Budget(
        project_id=data.project_id,
        code=code,
        display_number=display_number,
        name=data.name,
        base_date=data.base_date,
        revision_number=1,
        status="draft",
        row_version=1,
    )
    session.add(budget)
    session.flush()
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="create",
        before=None,
        after=_snapshot(budget),
        correlation_id=correlation_id,
    )
    session.commit()
    return _reload(session, budget.id)


def add_section(
    session: Session,
    budget_id: UUID,
    data: SectionCreate,
    correlation_id: UUID,
) -> Budget:
    budget = _get_budget(session, budget_id, lock=True)
    _ensure_mutable(budget, data.row_version)
    if data.parent_id:
        parent = repository.get_section(session, data.parent_id)
        if parent is None or parent.budget_id != budget.id:
            raise DomainError(
                "INVALID_SECTION_PARENT",
                "El rubro padre debe pertenecer al mismo presupuesto.",
                field="parent_id",
            )
    before = _snapshot(budget)
    label, prefix = WORK_CLASSIFICATIONS[data.classification]
    session.add(
        BudgetSection(
            budget_id=budget.id,
            parent_id=data.parent_id,
            code=prefix,
            name=label,
            classification=data.classification,
            work_classification_id=work_classification(session, data.classification).id,
            sort_order=list(WORK_CLASSIFICATIONS).index(data.classification) + 1,
        )
    )
    budget.row_version += 1
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="update",
        before=before,
        after=_snapshot(budget),
        correlation_id=correlation_id,
        reason="Rubro agregado",
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "SECTION_CODE_EXISTS",
            "El código del rubro ya existe en este presupuesto.",
            status_code=409,
            field="code",
        ) from exc
    return _reload(session, budget.id)


def add_item(
    session: Session,
    budget_id: UUID,
    section_id: UUID,
    data: ItemCreate,
    correlation_id: UUID,
) -> Budget:
    budget = _get_budget(session, budget_id, lock=True)
    _ensure_mutable(budget, data.row_version)
    section = repository.get_section(session, section_id)
    if section is None or section.budget_id != budget.id:
        raise DomainError("SECTION_NOT_FOUND", "No se encontró el rubro.", status_code=404)
    version = session.get(ApuVersion, data.apu_version_id)
    if version is None:
        raise DomainError("APU_VERSION_NOT_FOUND", "No se encontró la versión APU.", status_code=404)
    if version.status != "published":
        raise DomainError(
            "APU_VERSION_NOT_PUBLISHED",
            "Solo se pueden presupuestar versiones APU publicadas.",
            field="apu_version_id",
        )
    apu = session.get(Apu, version.apu_id)
    if apu.scope == "project" and apu.project_id != budget.project_id:
        raise DomainError(
            "APU_PROJECT_MISMATCH",
            "El APU pertenece a un proyecto diferente al presupuesto.",
            field="apu_version_id",
        )
    if apu.classification is not None and apu.classification != section.classification:
        raise DomainError(
            "APU_CLASSIFICATION_MISMATCH",
            "La clasificación oficial del APU no coincide con el rubro.",
            field="apu_version_id",
        )
    before = _snapshot(budget)
    session.add(
        BudgetItem(
            section_id=section.id,
            code=data.code.strip(),
            description=data.description.strip(),
            quantity=data.quantity,
            unit_id=apu.output_unit_id,
            apu_version_id=version.id,
            unit_price_cents=version.unit_price_cents,
            subtotal_cents=item_total(version.unit_price_cents, data.quantity),
            sort_order=data.sort_order,
        )
    )
    budget.row_version += 1
    session.flush()
    session.expire_all()
    budget = _get_budget(session, budget_id, lock=True)
    _recalculate(budget)
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="update",
        before=before,
        after=_snapshot(budget),
        correlation_id=correlation_id,
        reason="Partida agregada",
    )
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "ITEM_CODE_EXISTS",
            "El código de la partida ya existe en este rubro.",
            status_code=409,
            field="code",
        ) from exc
    return _reload(session, budget.id)


def add_adjustment(
    session: Session,
    budget_id: UUID,
    data: AdjustmentCreate,
    correlation_id: UUID,
) -> Budget:
    budget = _get_budget(session, budget_id, lock=True)
    _ensure_mutable(budget, data.row_version)
    before = _snapshot(budget)
    session.add(
        BudgetAdjustment(
            budget_id=budget.id,
            name=data.name.strip(),
            cost_type=data.cost_type,
            kind=data.kind,
            sort_order=data.sort_order,
            rate=data.rate,
            fixed_cents=data.fixed_cents,
            base=data.base,
        )
    )
    budget.row_version += 1
    session.flush()
    session.expire(budget, ["sections", "adjustments"])
    _recalculate(budget)
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="update",
        before=before,
        after=_snapshot(budget),
        correlation_id=correlation_id,
        reason="Ajuste agregado",
    )
    session.commit()
    return _reload(session, budget.id)


def recalculate_budget(
    session: Session,
    budget_id: UUID,
    row_version: int,
    correlation_id: UUID,
) -> Budget:
    budget = _get_budget(session, budget_id, lock=True)
    _ensure_mutable(budget, row_version)
    before = _snapshot(budget)
    _recalculate(budget)
    budget.row_version += 1
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="recalculate",
        before=before,
        after=_snapshot(budget),
        correlation_id=correlation_id,
    )
    session.commit()
    return _reload(session, budget.id)


def publish_budget(
    session: Session,
    budget_id: UUID,
    row_version: int,
    correlation_id: UUID,
    reason: str | None,
) -> Budget:
    budget = _get_budget(session, budget_id, lock=True)
    _ensure_mutable(budget, row_version)
    if not any(section.items for section in budget.sections):
        raise DomainError("PUBLISHING_BLOCKED", "Agregue al menos una partida antes de publicar.")
    before = _snapshot(budget)
    _recalculate(budget)
    budget.status = "published"
    budget.published_at = datetime.now(UTC)
    budget.row_version += 1
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="publish",
        before=before,
        after=_snapshot(budget),
        correlation_id=correlation_id,
        reason=reason,
    )
    session.commit()
    return _reload(session, budget.id)


def duplicate_budget(
    session: Session,
    budget_id: UUID,
    correlation_id: UUID,
    reason: str | None,
) -> Budget:
    source = _get_budget(session, budget_id)
    if source.status != "published":
        raise DomainError("BUDGET_NOT_PUBLISHED", "Solo se puede revisar un presupuesto publicado.")
    revision = repository.latest_revision(session, project_id=source.project_id, code=source.code) + 1
    draft = Budget(
        project_id=source.project_id,
        code=source.code,
        display_number=source.display_number,
        name=source.name,
        revision_number=revision,
        previous_budget_id=source.id,
        base_date=source.base_date,
        status="draft",
        row_version=1,
    )
    session.add(draft)
    session.flush()
    section_map: dict[UUID, BudgetSection] = {}
    for section in source.sections:
        clone = BudgetSection(
            budget_id=draft.id,
            code=section.code,
            name=section.name,
            classification=section.classification,
            work_classification_id=section.work_classification_id,
            sort_order=section.sort_order,
        )
        session.add(clone)
        session.flush()
        section_map[section.id] = clone
    for section in source.sections:
        clone = section_map[section.id]
        clone.parent_id = section_map[section.parent_id].id if section.parent_id else None
        for item in section.items:
            session.add(
                BudgetItem(
                    section_id=clone.id,
                    code=item.code,
                    description=item.description,
                    quantity=item.quantity,
                    unit_id=item.unit_id,
                    apu_version_id=item.apu_version_id,
                    unit_price_cents=item.unit_price_cents,
                    subtotal_cents=item.subtotal_cents,
                    sort_order=item.sort_order,
                )
            )
    for adjustment in source.adjustments:
        session.add(
            BudgetAdjustment(
                budget_id=draft.id,
                name=adjustment.name,
                cost_type=adjustment.cost_type,
                kind=adjustment.kind,
                sort_order=adjustment.sort_order,
                rate=adjustment.rate,
                fixed_cents=adjustment.fixed_cents,
                base=adjustment.base,
                amount_cents=adjustment.amount_cents,
            )
        )
    session.flush()
    session.expire(draft, ["sections", "adjustments"])
    _recalculate(draft)
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=draft.id,
        action="duplicate",
        before=None,
        after=_snapshot(draft),
        correlation_id=correlation_id,
        reason=reason or "Nueva revisión",
    )
    session.commit()
    return _reload(session, draft.id)


def get_budget_summary(session: Session, budget_id: UUID) -> BudgetSummary:
    budget = _get_budget(session, budget_id)
    project = session.get(Project, budget.project_id)
    if project is None:
        raise DomainError("PROJECT_NOT_FOUND", "No se encontró el proyecto.", status_code=404)

    section_totals = [
        SectionTotal(
            section_id=section.id,
            code=section.code,
            name=section.name,
            total_cents=sum(item.subtotal_cents for item in section.items),
        )
        for section in budget.sections
    ]
    category_totals: dict[str, int] = defaultdict(int)
    for section in budget.sections:
        for item in section.items:
            version = session.get(ApuVersion, item.apu_version_id)
            if version is None:
                raise DomainError("APU_VERSION_NOT_FOUND", "No se encontró la versión del APU.", status_code=409)
            item_categories: dict[str, int] = defaultdict(int)
            for component in version.components:
                resource = session.get(Resource, component.resource_id)
                if resource is None:
                    raise DomainError("RESOURCE_NOT_FOUND", "No se encontró el recurso.", status_code=409)
                item_categories[resource.category] += item_total(component.subtotal_cents, item.quantity)
            difference = item.subtotal_cents - sum(item_categories.values())
            if difference and item_categories:
                largest = max(item_categories, key=item_categories.get)
                item_categories[largest] += difference
            for category, total in item_categories.items():
                category_totals[category] += total

    indirect_total = sum(
        adjustment.amount_cents
        for adjustment in budget.adjustments
        if adjustment.cost_type == "indirect"
    )
    tax_total = sum(
        adjustment.amount_cents
        for adjustment in budget.adjustments
        if adjustment.cost_type == "tax"
    )
    return BudgetSummary(
        budget_id=budget.id,
        currency=project.currency,
        direct_total_cents=budget.direct_total_cents,
        adjustment_total_cents=budget.adjustment_total_cents,
        total_cents=budget.total_cents,
        cost_type_totals=[
            CostTypeTotal(cost_type="direct", total_cents=budget.direct_total_cents),
            CostTypeTotal(cost_type="indirect", total_cents=indirect_total),
            CostTypeTotal(cost_type="tax", total_cents=tax_total),
        ],
        resource_category_totals=[
            ResourceCategoryTotal(category=category, total_cents=total)
            for category, total in sorted(category_totals.items())
        ],
        section_totals=section_totals,
    )


def build_budget_export(
    session: Session,
    budget_id: UUID,
    correlation_id: UUID,
) -> tuple[str, bytes]:
    budget = _get_budget(session, budget_id)
    project = session.get(Project, budget.project_id)
    if project is None:
        raise DomainError("PROJECT_NOT_FOUND", "No se encontró el proyecto.", status_code=404)
    filename = export.export_filename(project, budget)
    content = export.build_budget_workbook(
        budget,
        session,
        exported_at=export.export_timestamp(),
    )
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="export",
        before=None,
        after={
            "filename": filename,
            "revision_number": budget.revision_number,
            "sha256": sha256(content).hexdigest(),
        },
        correlation_id=correlation_id,
    )
    session.commit()
    return filename, content
