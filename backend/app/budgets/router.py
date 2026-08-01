from uuid import UUID
from hashlib import sha256
from collections import defaultdict

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.budgets import export, repository, service
from app.budgets.schemas import (
    AdjustmentCreate,
    BudgetCreate,
    BudgetDuplicate,
    BudgetMutation,
    BudgetPublish,
    BudgetRead,
    BudgetSummary,
    CostTypeTotal,
    ItemCreate,
    ResourceCategoryTotal,
    SectionCreate,
    SectionTotal,
)
from app.core.database import get_session
from app.projects.models import Project
from app.apus.models import ApuVersion
from app.costs.calculator import item_total
from app.resources.models import Resource
from app.core.audit import write_audit_event


router = APIRouter(prefix="/budgets", tags=["budgets"])


@router.post("", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def create_budget(data: BudgetCreate, request: Request, session: Session = Depends(get_session)):
    return service.create_budget(session, data, request.state.correlation_id)


@router.get("", response_model=list[BudgetRead])
def list_budgets(project_id: UUID | None = None, session: Session = Depends(get_session)):
    return repository.list_budgets(session, project_id=project_id)


@router.get("/{budget_id}", response_model=BudgetRead)
def get_budget(budget_id: UUID, session: Session = Depends(get_session)):
    return service._get_budget(session, budget_id)


@router.post("/{budget_id}/sections", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def add_section(
    budget_id: UUID,
    data: SectionCreate,
    request: Request,
    session: Session = Depends(get_session),
):
    return service.add_section(session, budget_id, data, request.state.correlation_id)


@router.post(
    "/{budget_id}/sections/{section_id}/items",
    response_model=BudgetRead,
    status_code=status.HTTP_201_CREATED,
)
def add_item(
    budget_id: UUID,
    section_id: UUID,
    data: ItemCreate,
    request: Request,
    session: Session = Depends(get_session),
):
    return service.add_item(session, budget_id, section_id, data, request.state.correlation_id)


@router.post("/{budget_id}/adjustments", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def add_adjustment(
    budget_id: UUID,
    data: AdjustmentCreate,
    request: Request,
    session: Session = Depends(get_session),
):
    return service.add_adjustment(session, budget_id, data, request.state.correlation_id)


@router.post("/{budget_id}/recalculate", response_model=BudgetRead)
def recalculate(
    budget_id: UUID,
    data: BudgetMutation,
    request: Request,
    session: Session = Depends(get_session),
):
    return service.recalculate_budget(session, budget_id, data.row_version, request.state.correlation_id)


@router.post("/{budget_id}/publish", response_model=BudgetRead)
def publish(
    budget_id: UUID,
    data: BudgetPublish,
    request: Request,
    session: Session = Depends(get_session),
):
    return service.publish_budget(
        session,
        budget_id,
        data.row_version,
        request.state.correlation_id,
        data.reason,
    )


@router.post("/{budget_id}/duplicate", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def duplicate(
    budget_id: UUID,
    data: BudgetDuplicate,
    request: Request,
    session: Session = Depends(get_session),
):
    return service.duplicate_budget(session, budget_id, request.state.correlation_id, data.reason)


@router.get("/{budget_id}/summary", response_model=BudgetSummary)
def summary(budget_id: UUID, session: Session = Depends(get_session)):
    budget = service._get_budget(session, budget_id)
    project = session.get(Project, budget.project_id)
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
            item_categories: dict[str, int] = defaultdict(int)
            for component in version.components:
                resource = session.get(Resource, component.resource_id)
                item_categories[resource.category] += item_total(component.subtotal_cents, item.quantity)
            difference = item.subtotal_cents - sum(item_categories.values())
            if difference and item_categories:
                largest = max(item_categories, key=item_categories.get)
                item_categories[largest] += difference
            for category, total in item_categories.items():
                category_totals[category] += total
    indirect_total = sum(
        adjustment.amount_cents for adjustment in budget.adjustments if adjustment.cost_type == "indirect"
    )
    tax_total = sum(
        adjustment.amount_cents for adjustment in budget.adjustments if adjustment.cost_type == "tax"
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


@router.get("/{budget_id}/export.xlsx")
def export_excel(
    budget_id: UUID,
    request: Request,
    session: Session = Depends(get_session),
):
    budget = service._get_budget(session, budget_id)
    project = session.get(Project, budget.project_id)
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
        correlation_id=request.state.correlation_id,
    )
    session.commit()
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
