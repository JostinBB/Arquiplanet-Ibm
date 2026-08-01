from uuid import UUID

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, selectinload

from app.budgets.models import Budget, BudgetSection


def detail_statement() -> Select[tuple[Budget]]:
    return select(Budget).options(
        selectinload(Budget.sections).selectinload(BudgetSection.items),
        selectinload(Budget.adjustments),
    )


def get_budget(session: Session, budget_id: UUID, *, lock: bool = False) -> Budget | None:
    statement = detail_statement().where(Budget.id == budget_id)
    if lock:
        statement = statement.with_for_update()
    return session.execute(statement).unique().scalar_one_or_none()


def list_budgets(session: Session, *, project_id: UUID | None = None) -> list[Budget]:
    statement = detail_statement().where(Budget.archived_at.is_(None))
    if project_id:
        statement = statement.where(Budget.project_id == project_id)
    return list(session.execute(statement.order_by(Budget.code, Budget.revision_number)).unique().scalars())


def latest_revision(session: Session, *, project_id: UUID, code: str) -> int:
    return int(
        session.scalar(
            select(func.coalesce(func.max(Budget.revision_number), 0)).where(
                Budget.project_id == project_id,
                Budget.code == code,
            )
        )
        or 0
    )


def get_section(session: Session, section_id: UUID) -> BudgetSection | None:
    return session.get(BudgetSection, section_id)
