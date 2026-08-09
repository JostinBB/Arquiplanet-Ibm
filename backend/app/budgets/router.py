from uuid import UUID
from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.budgets import repository, service
from app.budgets.schemas import (
    AdjustmentCreate,
    BudgetCreate,
    BudgetDuplicate,
    BudgetMutation,
    BudgetPublish,
    BudgetRead,
    BudgetSummary,
    ItemCreate,
    SectionCreate,
)
from app.core.database import get_session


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
    return service.get_budget_summary(session, budget_id)


@router.get("/{budget_id}/export.xlsx")
def export_excel(
    budget_id: UUID,
    request: Request,
    session: Session = Depends(get_session),
):
    filename, content = service.build_budget_export(
        session,
        budget_id,
        request.state.correlation_id,
    )
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
