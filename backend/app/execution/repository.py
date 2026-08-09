from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.execution.models import DailyReport


def get_report(
    session: Session, report_id: UUID, *, for_update: bool = False
) -> DailyReport | None:
    statement = (
        select(DailyReport)
        .where(DailyReport.id == report_id)
        .options(
            selectinload(DailyReport.activities),
            selectinload(DailyReport.costs),
        )
    )
    if for_update:
        statement = statement.with_for_update(of=DailyReport).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def list_reports(
    session: Session,
    *,
    project_id: UUID | None = None,
    schedule_id: UUID | None = None,
    report_date: date | None = None,
    status: str | None = None,
    through_date: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[DailyReport]:
    statement = select(DailyReport).options(
        selectinload(DailyReport.activities), selectinload(DailyReport.costs)
    )
    if project_id is not None:
        statement = statement.where(DailyReport.project_id == project_id)
    if schedule_id is not None:
        statement = statement.where(DailyReport.schedule_id == schedule_id)
    if report_date is not None:
        statement = statement.where(DailyReport.report_date == report_date)
    if status is not None:
        statement = statement.where(DailyReport.status == status)
    if through_date is not None:
        statement = statement.where(DailyReport.report_date <= through_date)
    return list(
        session.scalars(
            statement.order_by(DailyReport.report_date.desc(), DailyReport.created_at.desc())
            .offset(offset)
            .limit(limit)
        ).all()
    )


def published_reports_through(
    session: Session, schedule_id: UUID, status_date: date
) -> list[DailyReport]:
    return list_reports(
        session,
        schedule_id=schedule_id,
        through_date=status_date,
        limit=100,
        offset=0,
    )
