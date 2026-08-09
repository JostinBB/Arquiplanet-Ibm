from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.execution import repository, service
from app.execution.schemas import (
    DailyReportCorrectionCreate,
    DailyReportCreate,
    DailyReportRead,
    DailyReportUpdate,
)


SessionDependency = Annotated[Session, Depends(get_session)]
router = APIRouter(prefix="/daily-reports", tags=["execution"])


@router.post("", response_model=DailyReportRead, status_code=status.HTTP_201_CREATED)
def create_report(data: DailyReportCreate, request: Request, session: SessionDependency):
    return service.create_report(session, data, request.state.correlation_id)


@router.get("", response_model=list[DailyReportRead])
def list_reports(
    session: SessionDependency,
    project_id: UUID | None = None,
    schedule_id: UUID | None = None,
    report_date: date | None = None,
    report_status: Annotated[
        Literal["draft", "published", "corrected"] | None, Query(alias="status")
    ] = None,
    through_date: date | None = None,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    return repository.list_reports(
        session,
        project_id=project_id,
        schedule_id=schedule_id,
        report_date=report_date,
        status=report_status,
        through_date=through_date,
        limit=limit,
        offset=offset,
    )


@router.get("/{report_id}", response_model=DailyReportRead)
def get_report(report_id: UUID, session: SessionDependency):
    return service._require_report(session, report_id)


@router.patch("/{report_id}", response_model=DailyReportRead)
def update_report(
    report_id: UUID,
    data: DailyReportUpdate,
    request: Request,
    session: SessionDependency,
):
    return service.update_report(session, report_id, data, request.state.correlation_id)


@router.delete("/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(report_id: UUID, request: Request, session: SessionDependency):
    service.delete_report(session, report_id, request.state.correlation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{report_id}/publish", response_model=DailyReportRead)
def publish_report(report_id: UUID, request: Request, session: SessionDependency):
    return service.publish_report(session, report_id, request.state.correlation_id)


@router.post(
    "/{report_id}/correct",
    response_model=DailyReportRead,
    status_code=status.HTTP_201_CREATED,
)
def correct_report(
    report_id: UUID,
    data: DailyReportCorrectionCreate,
    request: Request,
    session: SessionDependency,
):
    return service.create_correction(
        session, report_id, data.reason, request.state.correlation_id
    )
