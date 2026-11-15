from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analytics import service
from app.analytics.schemas import (
    AnalyticsAlertRead,
    ComparisonRead,
    CurveRead,
    OverviewRead,
    ProductivityRead,
)
from app.core.database import get_session


SessionDependency = Annotated[Session, Depends(get_session)]
router = APIRouter(prefix="/analytics/projects", tags=["analytics"])


@router.get("/{project_id}/overview", response_model=OverviewRead)
def overview(project_id: UUID, status_date: date, session: SessionDependency):
    return service.overview(session, project_id, status_date)


@router.get("/{project_id}/s-curve", response_model=CurveRead)
def s_curve(
    project_id: UUID,
    status_date: date,
    session: SessionDependency,
    bucket: Literal["day", "week"] = "week",
):
    return service.curve(session, project_id, status_date, bucket)


@router.get("/{project_id}/productivity", response_model=list[ProductivityRead])
def productivity(project_id: UUID, status_date: date, session: SessionDependency):
    return service.productivity(session, project_id, status_date)


@router.get("/{project_id}/alerts", response_model=list[AnalyticsAlertRead])
def alerts(project_id: UUID, status_date: date, session: SessionDependency):
    return service.alerts(session, project_id, status_date)


@router.get("/{project_id}/compare", response_model=ComparisonRead)
def compare(project_id: UUID, status_date: date, session: SessionDependency):
    return service.comparison(session, project_id, status_date)
