from datetime import date
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.errors import DomainError
from app.schedules import repository, service
from app.schedules.schemas import (
    ActivityCreate,
    ActivityRead,
    ActivityActualStateRead,
    ActivityUpdate,
    BaselineCreate,
    BaselineRead,
    CommitmentCreate,
    CommitmentRead,
    CommitmentUpdate,
    ConstraintCreate,
    ConstraintRead,
    ConstraintUpdate,
    DependencyCreate,
    DependencyRead,
    PpcRead,
    ForecastRead,
    ForecastRequest,
    ProgressCreate,
    ProgressRead,
    ScheduleCreate,
    ScheduleFromBudget,
    ScheduleRead,
    WeeklyPlanCreate,
    WeeklyPlanRead,
    WorkCalendarCreate,
    WorkCalendarExceptionCreate,
    WorkCalendarExceptionRead,
    WorkCalendarRead,
    WorkCalendarUpdate,
)


SessionDependency = Annotated[Session, Depends(get_session)]
calendar_router = APIRouter(prefix="/work-calendars", tags=["work-calendars"])
router = APIRouter(prefix="/schedules", tags=["schedules"])


@calendar_router.post("", response_model=WorkCalendarRead, status_code=status.HTTP_201_CREATED)
def create_calendar(
    data: WorkCalendarCreate, request: Request, session: SessionDependency
):
    calendar = service.create_calendar(session, data, request.state.correlation_id)
    return service.calendar_snapshot(session, calendar)


@calendar_router.get("", response_model=list[WorkCalendarRead])
def list_calendars(session: SessionDependency, project_id: UUID | None = None):
    return [
        service.calendar_snapshot(session, calendar)
        for calendar in repository.list_calendars(session, project_id=project_id)
    ]


@calendar_router.get("/{calendar_id}", response_model=WorkCalendarRead)
def get_calendar(calendar_id: UUID, session: SessionDependency):
    calendar = repository.get_calendar(session, calendar_id)
    if calendar is None:
        raise DomainError("CALENDAR_NOT_FOUND", "No se encontró el calendario.", status_code=404)
    return service.calendar_snapshot(session, calendar)


@calendar_router.patch("/{calendar_id}", response_model=WorkCalendarRead)
def update_calendar(
    calendar_id: UUID,
    data: WorkCalendarUpdate,
    request: Request,
    session: SessionDependency,
):
    calendar = service.update_calendar(
        session, calendar_id, data, request.state.correlation_id
    )
    return service.calendar_snapshot(session, calendar)


@calendar_router.post(
    "/{calendar_id}/exceptions",
    response_model=WorkCalendarExceptionRead,
    status_code=status.HTTP_201_CREATED,
)
def add_calendar_exception(
    calendar_id: UUID,
    data: WorkCalendarExceptionCreate,
    request: Request,
    session: SessionDependency,
):
    exception = service.add_calendar_exception(
        session, calendar_id, data, request.state.correlation_id
    )
    return {
        "id": exception.id,
        "exception_date": exception.exception_date,
        "is_working": exception.is_working,
        "description": exception.description,
    }


@router.post("", response_model=ScheduleRead, status_code=status.HTTP_201_CREATED)
def create_schedule(data: ScheduleCreate, request: Request, session: SessionDependency):
    schedule = service.create_schedule(session, data, request.state.correlation_id)
    return service.schedule_snapshot(session, schedule)


@router.post(
    "/from-budget", response_model=ScheduleRead, status_code=status.HTTP_201_CREATED
)
def generate_from_budget(
    data: ScheduleFromBudget, request: Request, session: SessionDependency
):
    schedule = service.generate_from_budget(session, data, request.state.correlation_id)
    return service.schedule_snapshot(session, schedule)


@router.get("", response_model=list[ScheduleRead])
def list_schedules(
    session: SessionDependency,
    project_id: UUID | None = None,
    budget_id: UUID | None = None,
    include_archived: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    schedules = repository.list_schedules(
        session,
        project_id=project_id,
        budget_id=budget_id,
        include_archived=include_archived,
        limit=limit,
        offset=offset,
    )
    return service.schedule_snapshots(session, schedules)


@router.get("/{schedule_id}", response_model=ScheduleRead)
def get_schedule(
    schedule_id: UUID,
    session: SessionDependency,
    include_archived: bool = False,
):
    schedule = service.require_schedule(
        session,
        schedule_id,
        include_archived=include_archived,
    )
    return service.schedule_snapshot(session, schedule)


@router.post(
    "/{schedule_id}/activities",
    response_model=ActivityRead,
    status_code=status.HTTP_201_CREATED,
)
def add_activity(
    schedule_id: UUID,
    data: ActivityCreate,
    request: Request,
    session: SessionDependency,
):
    return service._activity_snapshot(
        service.add_activity(
            session, schedule_id, data, request.state.correlation_id
        )
    )


@router.patch(
    "/{schedule_id}/activities/{activity_id}", response_model=ActivityRead
)
def update_activity(
    schedule_id: UUID,
    activity_id: UUID,
    data: ActivityUpdate,
    request: Request,
    session: SessionDependency,
):
    return service._activity_snapshot(
        service.update_activity(
            session,
            schedule_id,
            activity_id,
            data,
            request.state.correlation_id,
        )
    )


@router.post(
    "/{schedule_id}/dependencies",
    response_model=DependencyRead,
    status_code=status.HTTP_201_CREATED,
)
def add_dependency(
    schedule_id: UUID,
    data: DependencyCreate,
    request: Request,
    session: SessionDependency,
):
    dependency = service.add_dependency(
        session, schedule_id, data, request.state.correlation_id
    )
    return {
        "id": dependency.id,
        "predecessor_id": dependency.predecessor_id,
        "successor_id": dependency.successor_id,
        "dependency_type": dependency.dependency_type,
        "lag_days": dependency.lag_days,
    }


@router.delete(
    "/{schedule_id}/dependencies/{dependency_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_dependency(
    schedule_id: UUID,
    dependency_id: UUID,
    request: Request,
    session: SessionDependency,
) -> Response:
    service.delete_dependency(
        session, schedule_id, dependency_id, request.state.correlation_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{schedule_id}/recalculate", response_model=ScheduleRead)
def recalculate_schedule(
    schedule_id: UUID, request: Request, session: SessionDependency
):
    schedule = service.recalculate_schedule(
        session, schedule_id, request.state.correlation_id
    )
    return service.schedule_snapshot(session, schedule)


@router.post(
    "/{schedule_id}/baselines",
    response_model=BaselineRead,
    status_code=status.HTTP_201_CREATED,
)
def create_baseline(
    schedule_id: UUID,
    data: BaselineCreate,
    request: Request,
    session: SessionDependency,
):
    return service._baseline_snapshot(
        service.create_baseline(
            session, schedule_id, data, request.state.correlation_id
        )
    )


@router.get("/{schedule_id}/baselines", response_model=list[BaselineRead])
def list_baselines(schedule_id: UUID, session: SessionDependency):
    service.require_schedule(session, schedule_id)
    return [
        service._baseline_snapshot(item)
        for item in repository.list_baselines(session, schedule_id)
    ]


@router.get(
    "/{schedule_id}/baselines/{baseline_id}", response_model=BaselineRead
)
def get_baseline(
    schedule_id: UUID, baseline_id: UUID, session: SessionDependency
):
    return service._baseline_snapshot(
        service.get_baseline(session, schedule_id, baseline_id)
    )


@router.post(
    "/{schedule_id}/progress",
    response_model=ProgressRead,
    status_code=status.HTTP_201_CREATED,
)
def record_progress(
    schedule_id: UUID,
    data: ProgressCreate,
    request: Request,
    session: SessionDependency,
):
    return service._progress_snapshot(
        service.record_progress(
            session, schedule_id, data, request.state.correlation_id
        )
    )


@router.get("/{schedule_id}/progress", response_model=list[ProgressRead])
def list_progress(schedule_id: UUID, session: SessionDependency):
    service.require_schedule(session, schedule_id)
    return [
        service._progress_snapshot(item)
        for item in repository.list_progress(session, schedule_id)
    ]


@router.post(
    "/{schedule_id}/constraints",
    response_model=ConstraintRead,
    status_code=status.HTTP_201_CREATED,
)
def create_constraint(
    schedule_id: UUID,
    data: ConstraintCreate,
    request: Request,
    session: SessionDependency,
):
    return service._constraint_snapshot(
        service.create_constraint(
            session, schedule_id, data, request.state.correlation_id
        )
    )


@router.get("/{schedule_id}/constraints", response_model=list[ConstraintRead])
def list_constraints(schedule_id: UUID, session: SessionDependency):
    service.require_schedule(session, schedule_id)
    return [
        service._constraint_snapshot(item)
        for item in repository.list_constraints(session, schedule_id)
    ]


@router.patch(
    "/{schedule_id}/constraints/{constraint_id}", response_model=ConstraintRead
)
def update_constraint(
    schedule_id: UUID,
    constraint_id: UUID,
    data: ConstraintUpdate,
    request: Request,
    session: SessionDependency,
):
    return service._constraint_snapshot(
        service.update_constraint(
            session,
            schedule_id,
            constraint_id,
            data,
            request.state.correlation_id,
        )
    )


@router.post(
    "/{schedule_id}/weekly-plans",
    response_model=WeeklyPlanRead,
    status_code=status.HTTP_201_CREATED,
)
def create_weekly_plan(
    schedule_id: UUID,
    data: WeeklyPlanCreate,
    request: Request,
    session: SessionDependency,
):
    return service._weekly_plan_snapshot(
        service.create_weekly_plan(
            session, schedule_id, data, request.state.correlation_id
        )
    )


@router.get("/{schedule_id}/weekly-plans", response_model=list[WeeklyPlanRead])
def list_weekly_plans(schedule_id: UUID, session: SessionDependency):
    service.require_schedule(session, schedule_id)
    return [
        service._weekly_plan_snapshot(item)
        for item in repository.list_weekly_plans(session, schedule_id)
    ]


@router.post(
    "/{schedule_id}/weekly-plans/{plan_id}/commitments",
    response_model=CommitmentRead,
    status_code=status.HTTP_201_CREATED,
)
def add_commitment(
    schedule_id: UUID,
    plan_id: UUID,
    data: CommitmentCreate,
    request: Request,
    session: SessionDependency,
):
    return service._commitment_snapshot(
        service.add_commitment(
            session,
            schedule_id,
            plan_id,
            data,
            request.state.correlation_id,
        )
    )


@router.post(
    "/{schedule_id}/weekly-plans/{plan_id}/lock", response_model=WeeklyPlanRead
)
def lock_weekly_plan(
    schedule_id: UUID,
    plan_id: UUID,
    request: Request,
    session: SessionDependency,
):
    return service._weekly_plan_snapshot(
        service.lock_weekly_plan(
            session, schedule_id, plan_id, request.state.correlation_id
        )
    )


@router.patch(
    "/{schedule_id}/commitments/{commitment_id}", response_model=CommitmentRead
)
def update_commitment(
    schedule_id: UUID,
    commitment_id: UUID,
    data: CommitmentUpdate,
    request: Request,
    session: SessionDependency,
):
    return service._commitment_snapshot(
        service.update_commitment(
            session,
            schedule_id,
            commitment_id,
            data,
            request.state.correlation_id,
        )
    )


@router.delete(
    "/{schedule_id}/commitments/{commitment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_commitment(
    schedule_id: UUID,
    commitment_id: UUID,
    request: Request,
    session: SessionDependency,
) -> Response:
    service.delete_commitment(
        session, schedule_id, commitment_id, request.state.correlation_id
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{schedule_id}/ppc", response_model=list[PpcRead])
def get_ppc(schedule_id: UUID, session: SessionDependency):
    return service.ppc_summary(session, schedule_id)


@router.get(
    "/{schedule_id}/actual-state", response_model=list[ActivityActualStateRead]
)
def get_actual_state(
    schedule_id: UUID,
    status_date: date,
    session: SessionDependency,
):
    from app.execution.service import actual_states

    return actual_states(session, schedule_id, status_date)


@router.post("/{schedule_id}/forecast", response_model=ForecastRead)
def forecast_schedule(
    schedule_id: UUID,
    data: ForecastRequest,
    session: SessionDependency,
):
    return service.forecast_schedule(session, schedule_id, data.status_date)
