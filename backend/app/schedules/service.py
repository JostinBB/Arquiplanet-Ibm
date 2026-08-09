from collections import defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.budgets.models import Budget
from app.core.audit import write_audit_event
from app.core.errors import DomainError
from app.projects.models import Project
from app.schedules import repository
from app.schedules.calculator import (
    ActivitySpec,
    CalendarSpec,
    DependencySpec,
    ForecastActivitySpec,
    ScheduleCycleError,
    calculate_cpm,
    calculate_forecast,
    calculate_ppc,
    duration_days,
    validate_acyclic,
)
from app.schedules.models import (
    Schedule,
    ScheduleActivity,
    ScheduleActivityBudgetItem,
    ScheduleBaseline,
    ScheduleBaselineActivity,
    ScheduleConstraint,
    ScheduleDependency,
    ScheduleProgressEntry,
    WeeklyCommitment,
    WeeklyPlan,
    WorkCalendar,
    WorkCalendarException,
    WorkCalendarWeekday,
)
from app.schedules.schemas import (
    ActivityCreate,
    ActivityUpdate,
    BaselineCreate,
    CommitmentCreate,
    CommitmentUpdate,
    ConstraintCreate,
    ConstraintUpdate,
    DependencyCreate,
    ProgressCreate,
    ScheduleCreate,
    ScheduleFromBudget,
    WeeklyPlanCreate,
    WorkCalendarCreate,
    WorkCalendarExceptionCreate,
    WorkCalendarUpdate,
)


def _calendar_snapshot(calendar: WorkCalendar) -> dict:
    return {
        "id": calendar.id,
        "project_id": calendar.project_id,
        "name": calendar.name,
        "hours_per_day": calendar.hours_per_day,
        "timezone": calendar.timezone,
        "is_default": calendar.is_default,
        "row_version": calendar.row_version,
        "archived_at": calendar.archived_at,
        "weekdays": [
            {"weekday": weekday.weekday, "is_working": weekday.is_working}
            for weekday in sorted(calendar.weekdays, key=lambda item: item.weekday)
        ],
        "exceptions": [
            {
                "id": exception.id,
                "exception_date": exception.exception_date,
                "is_working": exception.is_working,
                "description": exception.description,
            }
            for exception in sorted(
                calendar.exceptions, key=lambda item: (item.exception_date, item.id)
            )
        ],
    }


def calendar_snapshot(session: Session, calendar: WorkCalendar) -> dict:
    loaded = repository.get_calendar(session, calendar.id)
    if loaded is None:
        raise DomainError("CALENDAR_NOT_FOUND", "No se encontró el calendario.", status_code=404)
    return _calendar_snapshot(loaded)


def _activity_snapshot(activity: ScheduleActivity) -> dict:
    return {
        "id": activity.id,
        "schedule_id": activity.schedule_id,
        "parent_id": activity.parent_id,
        "work_calendar_id": activity.work_calendar_id,
        "name": activity.name,
        "activity_type": activity.activity_type,
        "planned_start": activity.planned_start,
        "planned_finish": activity.planned_finish,
        "duration_days": activity.duration_days,
        "planned_quantity": activity.planned_quantity,
        "daily_productivity": activity.daily_productivity,
        "crews": activity.crews,
        "duration_source": activity.duration_source,
        "early_start": activity.early_start,
        "early_finish": activity.early_finish,
        "late_start": activity.late_start,
        "late_finish": activity.late_finish,
        "total_float_days": activity.total_float_days,
        "is_critical": activity.is_critical,
        "status": activity.status,
        "sort_order": activity.sort_order,
        "row_version": activity.row_version,
    }


def _baseline_snapshot(
    baseline: ScheduleBaseline,
    activities: list[ScheduleBaselineActivity] | None = None,
) -> dict:
    snapshot_activities = baseline.activities if activities is None else activities
    return {
        "id": baseline.id,
        "schedule_id": baseline.schedule_id,
        "number": baseline.number,
        "name": baseline.name,
        "reason": baseline.reason,
        "created_at": baseline.created_at,
        "activities": [
            {
                "activity_id": item.activity_id,
                "activity_name": item.activity_name,
                "planned_start": item.planned_start,
                "planned_finish": item.planned_finish,
                "duration_days": item.duration_days,
                "planned_quantity": item.planned_quantity,
            }
            for item in snapshot_activities
        ],
    }


def _progress_snapshot(entry: ScheduleProgressEntry) -> dict:
    return {
        "id": entry.id,
        "activity_id": entry.activity_id,
        "entry_date": entry.entry_date,
        "cumulative_quantity": entry.cumulative_quantity,
        "cumulative_percent": entry.cumulative_percent,
        "observation": entry.observation,
        "supersedes_entry_id": entry.supersedes_entry_id,
        "created_at": entry.created_at,
    }


def _constraint_snapshot(constraint: ScheduleConstraint) -> dict:
    return {
        "id": constraint.id,
        "activity_id": constraint.activity_id,
        "constraint_type": constraint.constraint_type,
        "description": constraint.description,
        "responsible": constraint.responsible,
        "required_by": constraint.required_by,
        "status": constraint.status,
        "released_on": constraint.released_on,
    }


def _commitment_snapshot(commitment: WeeklyCommitment) -> dict:
    return {
        "id": commitment.id,
        "weekly_plan_id": commitment.weekly_plan_id,
        "activity_id": commitment.activity_id,
        "committed_quantity": commitment.committed_quantity,
        "status": commitment.status,
        "failure_reason": commitment.failure_reason,
        "notes": commitment.notes,
    }


def _weekly_plan_snapshot(
    plan: WeeklyPlan,
    commitments: list[WeeklyCommitment] | None = None,
) -> dict:
    snapshot_commitments = plan.commitments if commitments is None else commitments
    return {
        "id": plan.id,
        "schedule_id": plan.schedule_id,
        "week_start": plan.week_start,
        "window_end": plan.week_start + timedelta(days=41),
        "status": plan.status,
        "notes": plan.notes,
        "locked_at": plan.locked_at,
        "commitments": [
            _commitment_snapshot(item)
            for item in sorted(snapshot_commitments, key=lambda value: str(value.id))
        ],
    }


def _schedule_snapshot(
    schedule: Schedule,
    budget: Budget,
    *,
    activities: list[ScheduleActivity],
    allocations: list[ScheduleActivityBudgetItem],
    dependencies: list[ScheduleDependency],
    baselines: list[ScheduleBaseline],
    progress: list[ScheduleProgressEntry],
    constraints: list[ScheduleConstraint],
    plans: list[WeeklyPlan],
    baseline_activities: dict[UUID, list[ScheduleBaselineActivity]],
    commitments: dict[UUID, list[WeeklyCommitment]],
) -> dict:
    return {
        "id": schedule.id,
        "budget_id": schedule.budget_id,
        "project_id": budget.project_id,
        "work_calendar_id": schedule.work_calendar_id,
        "name": schedule.name,
        "start_date": schedule.start_date,
        "status": schedule.status,
        "row_version": schedule.row_version,
        "archived_at": schedule.archived_at,
        "activities": [_activity_snapshot(activity) for activity in activities],
        "activity_budget_items": [
            {
                "activity_id": allocation.activity_id,
                "budget_item_id": allocation.budget_item_id,
                "allocated_quantity": allocation.allocated_quantity,
            }
            for allocation in allocations
        ],
        "dependencies": [
            {
                "id": dependency.id,
                "predecessor_id": dependency.predecessor_id,
                "successor_id": dependency.successor_id,
                "dependency_type": dependency.dependency_type,
                "lag_days": dependency.lag_days,
            }
            for dependency in dependencies
        ],
        "baselines": [
            _baseline_snapshot(
                baseline,
                baseline_activities.get(baseline.id, []),
            )
            for baseline in baselines
        ],
        "progress_entries": [_progress_snapshot(entry) for entry in progress],
        "constraints": [_constraint_snapshot(item) for item in constraints],
        "weekly_plans": [
            _weekly_plan_snapshot(plan, commitments.get(plan.id, []))
            for plan in plans
        ],
    }


def schedule_snapshots(session: Session, schedules: list[Schedule]) -> list[dict]:
    batch = repository.load_schedule_snapshot_batch(session, schedules)
    budgets = {budget.id: budget for budget in batch.budgets}
    activities_by_schedule = defaultdict(list)
    activity_schedule: dict[UUID, UUID] = {}
    for activity in batch.activities:
        activities_by_schedule[activity.schedule_id].append(activity)
        activity_schedule[activity.id] = activity.schedule_id

    allocations_by_schedule = defaultdict(list)
    for allocation in batch.allocations:
        schedule_id = activity_schedule.get(allocation.activity_id)
        if schedule_id is not None:
            allocations_by_schedule[schedule_id].append(allocation)

    dependencies_by_schedule = defaultdict(list)
    for dependency in batch.dependencies:
        schedule_id = activity_schedule.get(dependency.predecessor_id)
        if schedule_id is not None:
            dependencies_by_schedule[schedule_id].append(dependency)

    baselines_by_schedule = defaultdict(list)
    for baseline in batch.baselines:
        baselines_by_schedule[baseline.schedule_id].append(baseline)

    baseline_activities = defaultdict(list)
    for activity in batch.baseline_activities:
        baseline_activities[activity.baseline_id].append(activity)

    progress_by_schedule = defaultdict(list)
    for entry in batch.progress:
        schedule_id = activity_schedule.get(entry.activity_id)
        if schedule_id is not None:
            progress_by_schedule[schedule_id].append(entry)

    constraints_by_schedule = defaultdict(list)
    for constraint in batch.constraints:
        schedule_id = activity_schedule.get(constraint.activity_id)
        if schedule_id is not None:
            constraints_by_schedule[schedule_id].append(constraint)

    plans_by_schedule = defaultdict(list)
    for plan in batch.weekly_plans:
        plans_by_schedule[plan.schedule_id].append(plan)

    commitments = defaultdict(list)
    for commitment in batch.commitments:
        commitments[commitment.weekly_plan_id].append(commitment)

    snapshots = []
    for schedule in schedules:
        budget = budgets.get(schedule.budget_id)
        if budget is None:
            raise DomainError(
                "BUDGET_NOT_FOUND",
                "No se encontró el presupuesto.",
                status_code=404,
            )
        snapshots.append(
            _schedule_snapshot(
                schedule,
                budget,
                activities=activities_by_schedule[schedule.id],
                allocations=allocations_by_schedule[schedule.id],
                dependencies=dependencies_by_schedule[schedule.id],
                baselines=baselines_by_schedule[schedule.id],
                progress=progress_by_schedule[schedule.id],
                constraints=constraints_by_schedule[schedule.id],
                plans=plans_by_schedule[schedule.id],
                baseline_activities=baseline_activities,
                commitments=commitments,
            )
        )
    return snapshots


def schedule_snapshot(session: Session, schedule: Schedule) -> dict:
    return schedule_snapshots(session, [schedule])[0]


def require_schedule(
    session: Session,
    schedule_id: UUID,
    *,
    for_update: bool = False,
    include_archived: bool = False,
) -> Schedule:
    schedule = repository.get_schedule(session, schedule_id, for_update=for_update)
    if schedule is None or (schedule.archived_at is not None and not include_archived):
        raise DomainError("SCHEDULE_NOT_FOUND", "No se encontró el cronograma.", status_code=404)
    return schedule


def _require_activity(
    session: Session,
    schedule_id: UUID,
    activity_id: UUID,
    *,
    for_update: bool = False,
) -> ScheduleActivity:
    activity = repository.get_activity(
        session, schedule_id, activity_id, for_update=for_update
    )
    if activity is None:
        raise DomainError("ACTIVITY_NOT_FOUND", "No se encontró la actividad.", status_code=404)
    return activity


def _require_active_project(
    session: Session,
    project_id: UUID,
    *,
    for_update: bool = False,
) -> Project:
    statement = select(Project).where(Project.id == project_id)
    if for_update:
        statement = statement.with_for_update(of=Project).execution_options(
            populate_existing=True
        )
    project = session.scalar(statement)
    if project is None or project.archived_at is not None:
        raise DomainError(
            "PROJECT_NOT_FOUND",
            "No se encontró el proyecto.",
            status_code=404,
        )
    return project


def _lock_calendar_for_edit(
    session: Session,
    calendar_id: UUID,
) -> tuple[WorkCalendar, list[Schedule]]:
    calendar = repository.get_calendar(session, calendar_id)
    if calendar is None or calendar.archived_at is not None:
        raise DomainError("CALENDAR_NOT_FOUND", "No se encontró el calendario.", status_code=404)
    _require_active_project(session, calendar.project_id, for_update=True)
    schedules = repository.list_schedules(
        session,
        work_calendar_id=calendar.id,
        for_update=True,
    )
    calendar = repository.get_calendar(session, calendar_id, for_update=True)
    if calendar is None or calendar.archived_at is not None:
        raise DomainError("CALENDAR_NOT_FOUND", "No se encontró el calendario.", status_code=404)
    return calendar, schedules


def _create_calendar_record(
    session: Session,
    data: WorkCalendarCreate,
    correlation_id: UUID,
) -> WorkCalendar:
    _require_active_project(session, data.project_id, for_update=True)
    existing = repository.list_calendars(session, project_id=data.project_id)
    is_default = data.is_default if data.is_default is not None else not existing
    if is_default:
        for calendar in existing:
            calendar.is_default = False
            calendar.row_version += 1
    calendar = WorkCalendar(
        id=uuid4(),
        project_id=data.project_id,
        name=data.name,
        hours_per_day=data.hours_per_day,
        timezone=data.timezone,
        is_default=is_default,
        row_version=1,
    )
    calendar.weekdays = [
        WorkCalendarWeekday(weekday=weekday, is_working=weekday in data.working_weekdays)
        for weekday in range(7)
    ]
    session.add(calendar)
    write_audit_event(
        session,
        entity_type="work_calendar",
        entity_id=calendar.id,
        action="create",
        before=None,
        after={"project_id": calendar.project_id, "name": calendar.name},
        correlation_id=correlation_id,
    )
    return calendar


def create_calendar(
    session: Session, data: WorkCalendarCreate, correlation_id: UUID
) -> WorkCalendar:
    if any(
        item.name == data.name
        for item in repository.list_calendars(session, project_id=data.project_id)
    ):
        raise DomainError(
            "CALENDAR_NAME_EXISTS",
            "Ya existe un calendario con ese nombre en el proyecto.",
            status_code=409,
            field="name",
        )
    calendar = _create_calendar_record(session, data, correlation_id)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "CALENDAR_NAME_EXISTS",
            "Ya existe un calendario con ese nombre en el proyecto.",
            status_code=409,
            field="name",
        ) from exc
    return repository.get_calendar(session, calendar.id) or calendar


def update_calendar(
    session: Session,
    calendar_id: UUID,
    data: WorkCalendarUpdate,
    correlation_id: UUID,
) -> WorkCalendar:
    calendar, affected_schedules = _lock_calendar_for_edit(session, calendar_id)
    if calendar.row_version != data.row_version:
        raise DomainError(
            "VERSION_CONFLICT",
            "El calendario fue modificado por otro proceso.",
            status_code=409,
            field="row_version",
        )
    if (
        "is_default" in data.model_fields_set
        and data.is_default is False
        and calendar.is_default
    ):
        raise DomainError(
            "DEFAULT_CALENDAR_REQUIRED",
            "Elija otro calendario predeterminado antes de desactivar este.",
            status_code=409,
            field="is_default",
        )
    before = _calendar_snapshot(calendar)
    for field in ("name", "hours_per_day", "timezone"):
        if field in data.model_fields_set:
            setattr(calendar, field, getattr(data, field))
    if "working_weekdays" in data.model_fields_set:
        working = set(data.working_weekdays or [])
        by_day = {item.weekday: item for item in calendar.weekdays}
        for weekday in range(7):
            by_day[weekday].is_working = weekday in working
    if "is_default" in data.model_fields_set and data.is_default is not None:
        if data.is_default:
            for other in repository.list_calendars(session, project_id=calendar.project_id):
                if other.id != calendar.id and other.is_default:
                    other.is_default = False
                    other.row_version += 1
            calendar.is_default = True
    calendar.row_version += 1
    try:
        session.flush()
        if "working_weekdays" in data.model_fields_set:
            _invalidate_schedule_calculations(session, affected_schedules)
        write_audit_event(
            session,
            entity_type="work_calendar",
            entity_id=calendar.id,
            action="update",
            before=before,
            after=_calendar_snapshot(calendar),
            correlation_id=correlation_id,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "CALENDAR_NAME_EXISTS",
            "Ya existe un calendario con ese nombre en el proyecto.",
            status_code=409,
            field="name",
        ) from exc
    return repository.get_calendar(session, calendar.id) or calendar


def add_calendar_exception(
    session: Session,
    calendar_id: UUID,
    data: WorkCalendarExceptionCreate,
    correlation_id: UUID,
) -> WorkCalendarException:
    calendar, affected_schedules = _lock_calendar_for_edit(session, calendar_id)
    exception = WorkCalendarException(
        calendar_id=calendar.id,
        exception_date=data.exception_date,
        is_working=data.is_working,
        description=data.description,
    )
    session.add(exception)
    calendar.row_version += 1
    try:
        session.flush()
        _invalidate_schedule_calculations(session, affected_schedules)
        write_audit_event(
            session,
            entity_type="work_calendar_exception",
            entity_id=exception.id,
            action="create",
            before=None,
            after={
                "calendar_id": calendar.id,
                "exception_date": exception.exception_date,
                "is_working": exception.is_working,
            },
            correlation_id=correlation_id,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "CALENDAR_EXCEPTION_EXISTS",
            "Ya existe una excepción para esa fecha.",
            status_code=409,
            field="exception_date",
        ) from exc
    return exception


def _published_budget(session: Session, budget_id: UUID) -> Budget:
    budget = session.get(Budget, budget_id)
    if budget is None or budget.archived_at is not None:
        raise DomainError("BUDGET_NOT_FOUND", "No se encontró el presupuesto.", status_code=404)
    _require_active_project(session, budget.project_id, for_update=True)
    if budget.status != "published":
        raise DomainError(
            "BUDGET_NOT_PUBLISHED",
            "Solo un presupuesto publicado puede generar un cronograma.",
            status_code=409,
            field="budget_id",
        )
    return budget


def _calendar_for_schedule(
    session: Session,
    budget: Budget,
    calendar_id: UUID | None,
    correlation_id: UUID,
) -> WorkCalendar:
    if calendar_id is not None:
        calendar = repository.get_calendar(session, calendar_id)
        if (
            calendar is None
            or calendar.archived_at is not None
            or calendar.project_id != budget.project_id
        ):
            raise DomainError(
                "CALENDAR_PROJECT_MISMATCH",
                "El calendario debe pertenecer al mismo proyecto del presupuesto.",
                field="work_calendar_id",
            )
        return calendar
    calendar = repository.default_calendar(session, budget.project_id)
    if calendar is not None:
        return calendar
    return _create_calendar_record(
        session,
        WorkCalendarCreate(
            project_id=budget.project_id,
            name="Jornada Cuenca",
            is_default=True,
        ),
        correlation_id,
    )


def _new_schedule(
    session: Session,
    data: ScheduleCreate,
    correlation_id: UUID,
) -> Schedule:
    budget = _published_budget(session, data.budget_id)
    if repository.schedule_for_budget(session, budget.id) is not None:
        raise DomainError(
            "SCHEDULE_ALREADY_EXISTS",
            "El presupuesto ya tiene un cronograma.",
            status_code=409,
            field="budget_id",
        )
    calendar = _calendar_for_schedule(
        session, budget, data.work_calendar_id, correlation_id
    )
    # The generated default calendar and schedule are linked only by scalar IDs;
    # flush the parent first so SQLite and PostgreSQL see a valid FK target.
    session.flush()
    schedule = Schedule(
        id=uuid4(),
        budget_id=budget.id,
        work_calendar_id=calendar.id,
        name=data.name,
        start_date=data.start_date,
        status="draft",
        row_version=1,
    )
    session.add(schedule)
    write_audit_event(
        session,
        entity_type="schedule",
        entity_id=schedule.id,
        action="create",
        before=None,
        after={"budget_id": budget.id, "name": schedule.name},
        correlation_id=correlation_id,
    )
    return schedule


def create_schedule(
    session: Session, data: ScheduleCreate, correlation_id: UUID
) -> Schedule:
    schedule = _new_schedule(session, data, correlation_id)
    session.commit()
    return require_schedule(session, schedule.id)


def generate_from_budget(
    session: Session, data: ScheduleFromBudget, correlation_id: UUID
) -> Schedule:
    schedule = _new_schedule(session, data, correlation_id)
    items = repository.list_budget_items(session, data.budget_id, data.budget_item_ids)
    if {item.id for item in items} != set(data.budget_item_ids):
        session.rollback()
        raise DomainError(
            "BUDGET_ITEM_MISMATCH",
            "Todas las partidas elegidas deben pertenecer al presupuesto publicado.",
            field="budget_item_ids",
        )
    for index, item in enumerate(items, start=1):
        activity = ScheduleActivity(
            id=uuid4(),
            schedule_id=schedule.id,
            wbs_code=f"ACT-{index:04d}",
            name=item.description.strip(),
            activity_type="activity",
            planned_quantity=item.quantity,
            daily_productivity=None,
            crews=1,
            duration_days=None,
            duration_source="missing",
            status="planned",
            sort_order=index,
            row_version=1,
        )
        session.add(activity)
        session.add(
            ScheduleActivityBudgetItem(
                activity_id=activity.id,
                budget_item_id=item.id,
                allocated_quantity=item.quantity,
            )
        )
    session.commit()
    return require_schedule(session, schedule.id)


def _validate_activity_calendar(
    session: Session, schedule: Schedule, calendar_id: UUID | None
) -> None:
    if calendar_id is None:
        return
    calendar = repository.get_calendar(session, calendar_id)
    budget = session.get(Budget, schedule.budget_id)
    if (
        calendar is None
        or calendar.archived_at is not None
        or budget is None
        or calendar.project_id != budget.project_id
    ):
        raise DomainError(
            "CALENDAR_PROJECT_MISMATCH",
            "El calendario de la actividad debe pertenecer a esta obra.",
            field="work_calendar_id",
        )


def add_activity(
    session: Session,
    schedule_id: UUID,
    data: ActivityCreate,
    correlation_id: UUID,
) -> ScheduleActivity:
    schedule = require_schedule(session, schedule_id, for_update=True)
    _validate_activity_calendar(session, schedule, data.work_calendar_id)
    if data.parent_id is not None:
        _require_activity(session, schedule.id, data.parent_id)
    quantity = data.planned_quantity
    if data.activity_type == "milestone":
        duration = 0
        source = "milestone"
    elif data.duration_days is not None:
        duration = data.duration_days
        source = "manual"
    elif data.daily_productivity is not None:
        if quantity is None:
            raise DomainError(
                "ACTIVITY_QUANTITY_REQUIRED",
                "La cantidad planificada es obligatoria para calcular por rendimiento.",
                field="planned_quantity",
            )
        duration = duration_days(quantity, data.daily_productivity, data.crews)
        source = "productivity"
    else:
        duration = None
        source = "missing"
    existing = repository.list_activities(session, schedule.id)
    sequence = len(existing) + 1
    activity = ScheduleActivity(
        id=uuid4(),
        schedule_id=schedule.id,
        parent_id=data.parent_id,
        work_calendar_id=data.work_calendar_id,
        wbs_code=f"ACT-{sequence:04d}",
        name=data.name,
        activity_type=data.activity_type,
        planned_quantity=quantity,
        daily_productivity=data.daily_productivity,
        crews=data.crews,
        duration_days=duration,
        duration_source=source,
        status="planned",
        sort_order=data.sort_order if data.sort_order is not None else sequence,
        row_version=1,
    )
    session.add(activity)
    schedule.row_version += 1
    write_audit_event(
        session,
        entity_type="schedule_activity",
        entity_id=activity.id,
        action="create",
        before=None,
        after=_activity_snapshot(activity),
        correlation_id=correlation_id,
    )
    session.commit()
    return _require_activity(session, schedule.id, activity.id)


def _clear_calculation(session: Session, schedule_id: UUID) -> None:
    for activity in repository.list_activities(session, schedule_id):
        activity.planned_start = None
        activity.planned_finish = None
        activity.early_start = None
        activity.early_finish = None
        activity.late_start = None
        activity.late_finish = None
        activity.total_float_days = None
        activity.is_critical = False


def _invalidate_schedule_calculations(
    session: Session,
    schedules: list[Schedule],
) -> None:
    for schedule in schedules:
        _clear_calculation(session, schedule.id)
        schedule.row_version += 1


def update_activity(
    session: Session,
    schedule_id: UUID,
    activity_id: UUID,
    data: ActivityUpdate,
    correlation_id: UUID,
) -> ScheduleActivity:
    schedule = require_schedule(session, schedule_id, for_update=True)
    activity = _require_activity(session, schedule.id, activity_id, for_update=True)
    if activity.row_version != data.row_version:
        raise DomainError(
            "VERSION_CONFLICT",
            "La actividad fue modificada por otro proceso.",
            status_code=409,
            field="row_version",
        )
    if "work_calendar_id" in data.model_fields_set:
        _validate_activity_calendar(session, schedule, data.work_calendar_id)
    if "parent_id" in data.model_fields_set and data.parent_id is not None:
        if data.parent_id == activity.id:
            raise DomainError(
                "INVALID_ACTIVITY_PARENT",
                "Una actividad no puede ser su propio nivel superior.",
                field="parent_id",
            )
        candidate_id = data.parent_id
        visited: set[UUID] = set()
        while candidate_id is not None:
            if candidate_id == activity.id or candidate_id in visited:
                raise DomainError(
                    "ACTIVITY_PARENT_CYCLE",
                    "La jerarquía de actividades no puede contener ciclos.",
                    status_code=409,
                    field="parent_id",
                )
            visited.add(candidate_id)
            candidate = _require_activity(session, schedule.id, candidate_id)
            candidate_id = candidate.parent_id
    next_type = (
        data.activity_type
        if "activity_type" in data.model_fields_set
        else activity.activity_type
    )
    next_quantity = (
        data.planned_quantity
        if "planned_quantity" in data.model_fields_set
        else activity.planned_quantity
    )
    manual_duration_wins = (
        "duration_days" in data.model_fields_set and data.duration_days is not None
    )
    next_productivity = (
        data.daily_productivity
        if "daily_productivity" in data.model_fields_set
        else activity.daily_productivity
    )
    if (
        next_type != "milestone"
        and not manual_duration_wins
        and next_productivity is not None
        and next_quantity is None
    ):
        raise DomainError(
            "ACTIVITY_QUANTITY_REQUIRED",
            "La cantidad planificada es obligatoria para calcular por rendimiento.",
            field="planned_quantity",
        )
    if (
        next_type == "milestone"
        and "duration_days" in data.model_fields_set
        and data.duration_days not in (None, 0)
    ):
        raise DomainError(
            "MILESTONE_DURATION_INVALID",
            "Un hito siempre tiene duración cero.",
            field="duration_days",
        )
    if next_type == "activity" and data.duration_days == 0:
        raise DomainError(
            "ACTIVITY_DURATION_INVALID",
            "Una actividad debe durar al menos un día; use hito para duración cero.",
            field="duration_days",
        )
    before = _activity_snapshot(activity)
    for field in (
        "name",
        "parent_id",
        "work_calendar_id",
        "activity_type",
        "planned_quantity",
        "crews",
        "sort_order",
    ):
        if field in data.model_fields_set:
            setattr(activity, field, getattr(data, field))
    if activity.activity_type == "milestone":
        activity.duration_days = 0
        activity.duration_source = "milestone"
        activity.daily_productivity = None
    elif "duration_days" in data.model_fields_set and data.duration_days is not None:
        activity.duration_days = data.duration_days
        activity.duration_source = "manual"
        activity.daily_productivity = None
    else:
        if "daily_productivity" in data.model_fields_set:
            activity.daily_productivity = data.daily_productivity
        if "duration_days" in data.model_fields_set and data.duration_days is None:
            activity.duration_days = None
        if activity.daily_productivity is not None:
            if activity.planned_quantity is None:
                raise DomainError(
                    "ACTIVITY_QUANTITY_REQUIRED",
                    "La cantidad planificada es obligatoria para calcular por rendimiento.",
                    field="planned_quantity",
                )
            activity.duration_days = duration_days(
                activity.planned_quantity, activity.daily_productivity, activity.crews
            )
            activity.duration_source = "productivity"
        elif activity.duration_source != "manual" or "duration_days" in data.model_fields_set:
            activity.duration_days = None
            activity.duration_source = "missing"
    activity.row_version += 1
    schedule.row_version += 1
    _clear_calculation(session, schedule.id)
    write_audit_event(
        session,
        entity_type="schedule_activity",
        entity_id=activity.id,
        action="update",
        before=before,
        after=_activity_snapshot(activity),
        correlation_id=correlation_id,
    )
    session.commit()
    return _require_activity(session, schedule.id, activity.id)


def add_dependency(
    session: Session,
    schedule_id: UUID,
    data: DependencyCreate,
    correlation_id: UUID,
) -> ScheduleDependency:
    schedule = require_schedule(session, schedule_id, for_update=True)
    _require_activity(session, schedule.id, data.predecessor_id)
    _require_activity(session, schedule.id, data.successor_id)
    existing = repository.list_dependencies(session, schedule.id)
    if any(
        item.predecessor_id == data.predecessor_id
        and item.successor_id == data.successor_id
        for item in existing
    ):
        raise DomainError(
            "SCHEDULE_DEPENDENCY_EXISTS",
            "La dependencia ya existe.",
            status_code=409,
        )
    edges = [
        DependencySpec(
            item.predecessor_id,
            item.successor_id,
            item.dependency_type,
            item.lag_days,
        )
        for item in existing
    ]
    edges.append(
        DependencySpec(
            data.predecessor_id,
            data.successor_id,
            data.dependency_type,
            data.lag_days,
        )
    )
    try:
        validate_acyclic(edges)
    except ScheduleCycleError as exc:
        raise DomainError(
            "SCHEDULE_DEPENDENCY_CYCLE",
            "La dependencia crea un ciclo en el cronograma.",
            status_code=409,
        ) from exc
    dependency = ScheduleDependency(
        id=uuid4(),
        predecessor_id=data.predecessor_id,
        successor_id=data.successor_id,
        dependency_type=data.dependency_type,
        lag_days=data.lag_days,
    )
    schedule.row_version += 1
    _clear_calculation(session, schedule.id)
    session.add(dependency)
    try:
        session.flush()
        write_audit_event(
            session,
            entity_type="schedule_dependency",
            entity_id=dependency.id,
            action="create",
            before=None,
            after={
                "predecessor_id": dependency.predecessor_id,
                "successor_id": dependency.successor_id,
                "dependency_type": dependency.dependency_type,
                "lag_days": dependency.lag_days,
            },
            correlation_id=correlation_id,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "SCHEDULE_DEPENDENCY_EXISTS",
            "La dependencia ya existe.",
            status_code=409,
        ) from exc
    return dependency


def delete_dependency(
    session: Session,
    schedule_id: UUID,
    dependency_id: UUID,
    correlation_id: UUID,
) -> None:
    schedule = require_schedule(session, schedule_id, for_update=True)
    dependency = repository.get_dependency(session, schedule.id, dependency_id)
    if dependency is None:
        raise DomainError(
            "SCHEDULE_DEPENDENCY_NOT_FOUND",
            "No se encontró la dependencia.",
            status_code=404,
        )
    before = {
        "predecessor_id": dependency.predecessor_id,
        "successor_id": dependency.successor_id,
    }
    session.delete(dependency)
    schedule.row_version += 1
    _clear_calculation(session, schedule.id)
    write_audit_event(
        session,
        entity_type="schedule_dependency",
        entity_id=dependency.id,
        action="delete",
        before=before,
        after=None,
        correlation_id=correlation_id,
    )
    session.commit()


def _calendar_spec(calendar: WorkCalendar) -> CalendarSpec:
    return CalendarSpec(
        working_weekdays={item.weekday for item in calendar.weekdays if item.is_working},
        exceptions={item.exception_date: item.is_working for item in calendar.exceptions},
    )


def recalculate_schedule(
    session: Session, schedule_id: UUID, correlation_id: UUID
) -> Schedule:
    schedule = require_schedule(session, schedule_id, for_update=True)
    activities = repository.list_activities(session, schedule.id)
    missing = [activity for activity in activities if activity.duration_days is None]
    if missing:
        raise DomainError(
            "SCHEDULE_MISSING_DURATION",
            "Complete la duración o el rendimiento de todas las actividades antes de recalcular.",
            field="duration_days",
        )
    calendar = repository.get_calendar(
        session,
        schedule.work_calendar_id,
        for_update=True,
    )
    if calendar is None:
        raise DomainError("CALENDAR_NOT_FOUND", "No se encontró el calendario.", status_code=404)
    dependencies = repository.list_dependencies(session, schedule.id)
    try:
        results = calculate_cpm(
            [ActivitySpec(activity.id, activity.duration_days or 0) for activity in activities],
            [
                DependencySpec(
                    item.predecessor_id,
                    item.successor_id,
                    item.dependency_type,
                    item.lag_days,
                )
                for item in dependencies
            ],
            start_date=schedule.start_date,
            calendar=_calendar_spec(calendar),
        )
    except ScheduleCycleError as exc:
        raise DomainError(
            "SCHEDULE_DEPENDENCY_CYCLE",
            "Las dependencias crean un ciclo en el cronograma.",
            status_code=409,
        ) from exc
    for activity in activities:
        result = results[activity.id]
        activity.planned_start = result.early_start
        activity.planned_finish = result.early_finish
        activity.early_start = result.early_start
        activity.early_finish = result.early_finish
        activity.late_start = result.late_start
        activity.late_finish = result.late_finish
        activity.total_float_days = result.total_float_days
        activity.is_critical = result.is_critical
    schedule.row_version += 1
    write_audit_event(
        session,
        entity_type="schedule",
        entity_id=schedule.id,
        action="recalculate",
        before=None,
        after={"activities": len(activities)},
        correlation_id=correlation_id,
    )
    session.commit()
    return require_schedule(session, schedule.id)


def forecast_schedule(session: Session, schedule_id: UUID, status_date: date) -> dict:
    from app.execution.service import actual_states

    schedule = require_schedule(session, schedule_id)
    activities = repository.list_activities(session, schedule.id)
    dependencies = repository.list_dependencies(session, schedule.id)
    state_by_id = {
        state.activity_id: state
        for state in actual_states(session, schedule.id, status_date)
    }
    default_calendar = repository.get_calendar(session, schedule.work_calendar_id)
    if default_calendar is None:
        raise DomainError(
            "CALENDAR_NOT_FOUND", "No se encontró el calendario.", status_code=404
        )
    calendars_by_activity: dict[UUID, CalendarSpec] = {}
    for calendar_id in {
        activity.work_calendar_id
        for activity in activities
        if activity.work_calendar_id is not None
    }:
        calendar = repository.get_calendar(session, calendar_id)
        if calendar is None:
            raise DomainError(
                "CALENDAR_NOT_FOUND", "No se encontró el calendario de una actividad.", status_code=404
            )
        for activity in activities:
            if activity.work_calendar_id == calendar_id:
                calendars_by_activity[activity.id] = _calendar_spec(calendar)

    result = calculate_forecast(
        activities=[
            ForecastActivitySpec(
                activity_id=activity.id,
                planned_duration_days=activity.duration_days,
                actual_start=state_by_id[activity.id].actual_start,
                actual_finish=state_by_id[activity.id].actual_finish,
                remaining_duration_days=state_by_id[activity.id].remaining_duration_days,
                status=state_by_id[activity.id].status,
            )
            for activity in activities
        ],
        dependencies=[
            DependencySpec(
                predecessor_id=dependency.predecessor_id,
                successor_id=dependency.successor_id,
                dependency_type=dependency.dependency_type,
                lag_days=dependency.lag_days,
            )
            for dependency in dependencies
        ],
        status_date=status_date,
        default_calendar=_calendar_spec(default_calendar),
        calendars_by_activity=calendars_by_activity,
    )
    return {
        "schedule_id": schedule.id,
        "status_date": result.status_date,
        "projected_finish": result.projected_finish,
        "activities": [
            {
                "activity_id": item.activity_id,
                "actual_start": item.actual_start,
                "actual_finish": item.actual_finish,
                "forecast_start": item.forecast_start,
                "forecast_finish": item.forecast_finish,
                "remaining_duration_days": item.remaining_duration_days,
                "calendar_source": item.calendar_source,
                "warning_codes": list(item.warning_codes),
            }
            for item in result.activities.values()
        ],
        "warning_codes": list(result.warning_codes),
    }


def create_baseline(
    session: Session,
    schedule_id: UUID,
    data: BaselineCreate,
    correlation_id: UUID,
) -> ScheduleBaseline:
    schedule = require_schedule(session, schedule_id, for_update=True)
    activities = repository.list_activities(session, schedule.id)
    if not activities or any(
        activity.duration_days is None or activity.planned_start is None
        for activity in activities
    ):
        raise DomainError(
            "SCHEDULE_NOT_RECALCULATED",
            "Recalcule el cronograma antes de guardar la línea base.",
            status_code=409,
        )
    baseline = ScheduleBaseline(
        id=uuid4(),
        schedule_id=schedule.id,
        number=repository.next_baseline_number(session, schedule.id),
        name=data.name,
        reason=data.reason,
        created_at=datetime.now(UTC),
    )
    session.add(baseline)
    for activity in activities:
        session.add(
            ScheduleBaselineActivity(
                baseline_id=baseline.id,
                activity_id=activity.id,
                wbs_code=activity.wbs_code,
                activity_name=activity.name,
                planned_start=activity.planned_start,
                planned_finish=activity.planned_finish,
                duration_days=activity.duration_days,
                planned_quantity=activity.planned_quantity,
            )
        )
    write_audit_event(
        session,
        entity_type="schedule_baseline",
        entity_id=baseline.id,
        action="create",
        before=None,
        after={"schedule_id": schedule.id, "number": baseline.number, "name": baseline.name},
        correlation_id=correlation_id,
        reason=baseline.reason,
    )
    session.commit()
    stored = repository.get_baseline(session, schedule.id, baseline.id)
    if stored is None:
        raise DomainError("BASELINE_NOT_FOUND", "No se encontró la línea base.", status_code=404)
    return stored


def get_baseline(session: Session, schedule_id: UUID, baseline_id: UUID) -> ScheduleBaseline:
    require_schedule(session, schedule_id)
    baseline = repository.get_baseline(session, schedule_id, baseline_id)
    if baseline is None:
        raise DomainError("BASELINE_NOT_FOUND", "No se encontró la línea base.", status_code=404)
    return baseline


def record_progress(
    session: Session,
    schedule_id: UUID,
    data: ProgressCreate,
    correlation_id: UUID,
) -> ScheduleProgressEntry:
    schedule = require_schedule(session, schedule_id, for_update=True)
    activity = _require_activity(session, schedule.id, data.activity_id, for_update=True)
    active_history = repository.active_progress_history(session, activity.id)
    current = active_history[-1] if active_history else None
    if data.supersedes_entry_id is not None:
        if current is None or current.id != data.supersedes_entry_id:
            raise DomainError(
                "PROGRESS_CORRECTION_NOT_CURRENT",
                "La corrección debe reemplazar el avance vigente.",
                status_code=409,
                field="supersedes_entry_id",
            )
        previous = active_history[-2] if len(active_history) > 1 else None
        if previous is not None and data.entry_date < previous.entry_date:
            raise DomainError(
                "PROGRESS_CORRECTION_DATE_BEFORE_HISTORY",
                "La corrección no puede quedar antes del avance válido anterior.",
                status_code=409,
                field="entry_date",
            )
        if previous is not None and (
            data.cumulative_quantity < previous.cumulative_quantity
            or data.cumulative_percent < previous.cumulative_percent
        ):
            raise DomainError(
                "PROGRESS_CORRECTION_BEFORE_HISTORY",
                "La corrección no puede disminuir el avance válido anterior.",
                status_code=409,
                field="supersedes_entry_id",
            )
    elif current is not None:
        if data.entry_date < current.entry_date:
            raise DomainError(
                "PROGRESS_DATE_BEFORE_CURRENT",
                "La fecha del avance no puede ser anterior al avance vigente.",
                status_code=409,
                field="entry_date",
            )
        if (
            data.cumulative_quantity < current.cumulative_quantity
            or data.cumulative_percent < current.cumulative_percent
        ):
            raise DomainError(
                "PROGRESS_DECREASE_REQUIRES_CORRECTION",
                "Para disminuir el avance debe registrar una corrección del valor vigente.",
                status_code=409,
                field="supersedes_entry_id",
            )
    entry = ScheduleProgressEntry(
        id=uuid4(),
        activity_id=activity.id,
        entry_date=data.entry_date,
        cumulative_quantity=data.cumulative_quantity,
        cumulative_percent=data.cumulative_percent,
        observation=data.observation.strip() if data.observation else None,
        supersedes_entry_id=data.supersedes_entry_id,
    )
    session.add(entry)
    if data.cumulative_percent == Decimal("100"):
        activity.status = "completed"
    elif data.cumulative_percent > 0:
        activity.status = "in_progress"
    else:
        activity.status = "planned"
    activity.row_version += 1
    write_audit_event(
        session,
        entity_type="schedule_progress",
        entity_id=entry.id,
        action="create",
        before=None,
        after=_progress_snapshot(entry),
        correlation_id=correlation_id,
    )
    session.commit()
    return entry


def create_constraint(
    session: Session,
    schedule_id: UUID,
    data: ConstraintCreate,
    correlation_id: UUID,
) -> ScheduleConstraint:
    schedule = require_schedule(session, schedule_id, for_update=True)
    _require_activity(session, schedule.id, data.activity_id)
    constraint = ScheduleConstraint(
        id=uuid4(),
        activity_id=data.activity_id,
        constraint_type=data.constraint_type,
        description=data.description,
        responsible=data.responsible,
        required_by=data.required_by,
        status="open",
    )
    session.add(constraint)
    write_audit_event(
        session,
        entity_type="schedule_constraint",
        entity_id=constraint.id,
        action="create",
        before=None,
        after=_constraint_snapshot(constraint),
        correlation_id=correlation_id,
    )
    session.commit()
    return constraint


def update_constraint(
    session: Session,
    schedule_id: UUID,
    constraint_id: UUID,
    data: ConstraintUpdate,
    correlation_id: UUID,
) -> ScheduleConstraint:
    require_schedule(session, schedule_id, for_update=True)
    constraint = repository.get_constraint(
        session,
        schedule_id,
        constraint_id,
        for_update=True,
    )
    if constraint is None:
        raise DomainError("CONSTRAINT_NOT_FOUND", "No se encontró la restricción.", status_code=404)
    if constraint.status == "released":
        raise DomainError(
            "CONSTRAINT_RELEASE_IMMUTABLE",
            "Una restricción liberada ya no puede modificarse.",
            status_code=409,
        )
    before = _constraint_snapshot(constraint)
    constraint.status = data.status
    constraint.released_on = data.released_on
    write_audit_event(
        session,
        entity_type="schedule_constraint",
        entity_id=constraint.id,
        action="update",
        before=before,
        after=_constraint_snapshot(constraint),
        correlation_id=correlation_id,
    )
    session.commit()
    return constraint


def create_weekly_plan(
    session: Session,
    schedule_id: UUID,
    data: WeeklyPlanCreate,
    correlation_id: UUID,
) -> WeeklyPlan:
    schedule = require_schedule(session, schedule_id, for_update=True)
    if any(
        item.week_start == data.week_start
        for item in repository.list_weekly_plans(session, schedule.id)
    ):
        raise DomainError(
            "WEEKLY_PLAN_EXISTS",
            "Ya existe un plan para esa semana.",
            status_code=409,
            field="week_start",
        )
    plan = WeeklyPlan(
        id=uuid4(),
        schedule_id=schedule.id,
        week_start=data.week_start,
        status="draft",
        notes=data.notes.strip() if data.notes else None,
    )
    session.add(plan)
    try:
        session.flush()
        write_audit_event(
            session,
            entity_type="weekly_plan",
            entity_id=plan.id,
            action="create",
            before=None,
            after={"schedule_id": schedule.id, "week_start": plan.week_start},
            correlation_id=correlation_id,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "WEEKLY_PLAN_EXISTS",
            "Ya existe un plan para esa semana.",
            status_code=409,
            field="week_start",
        ) from exc
    return repository.get_weekly_plan(session, schedule.id, plan.id) or plan


def add_commitment(
    session: Session,
    schedule_id: UUID,
    plan_id: UUID,
    data: CommitmentCreate,
    correlation_id: UUID,
) -> WeeklyCommitment:
    schedule = require_schedule(session, schedule_id, for_update=True)
    plan = repository.get_weekly_plan(session, schedule.id, plan_id, for_update=True)
    if plan is None:
        raise DomainError("WEEKLY_PLAN_NOT_FOUND", "No se encontró el plan semanal.", status_code=404)
    if plan.status == "locked":
        raise DomainError(
            "WEEKLY_PLAN_LOCKED",
            "No se pueden agregar compromisos a un plan bloqueado.",
            status_code=409,
        )
    _require_activity(session, schedule.id, data.activity_id)
    if any(item.activity_id == data.activity_id for item in plan.commitments):
        raise DomainError(
            "WEEKLY_COMMITMENT_EXISTS",
            "La actividad ya está comprometida en ese plan.",
            status_code=409,
        )
    commitment = WeeklyCommitment(
        id=uuid4(),
        weekly_plan_id=plan.id,
        activity_id=data.activity_id,
        committed_quantity=data.committed_quantity,
        status="planned",
        notes=data.notes.strip() if data.notes else None,
    )
    session.add(commitment)
    try:
        session.flush()
        write_audit_event(
            session,
            entity_type="weekly_commitment",
            entity_id=commitment.id,
            action="create",
            before=None,
            after=_commitment_snapshot(commitment),
            correlation_id=correlation_id,
        )
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DomainError(
            "WEEKLY_COMMITMENT_EXISTS",
            "La actividad ya está comprometida en ese plan.",
            status_code=409,
        ) from exc
    return commitment


def lock_weekly_plan(
    session: Session,
    schedule_id: UUID,
    plan_id: UUID,
    correlation_id: UUID,
) -> WeeklyPlan:
    schedule = require_schedule(session, schedule_id, for_update=True)
    plan = repository.get_weekly_plan(session, schedule.id, plan_id, for_update=True)
    if plan is None:
        raise DomainError("WEEKLY_PLAN_NOT_FOUND", "No se encontró el plan semanal.", status_code=404)
    if plan.status == "locked":
        return plan
    active_commitments = [item for item in plan.commitments if item.status != "withdrawn"]
    if not active_commitments:
        raise DomainError(
            "WEEKLY_PLAN_EMPTY",
            "Agregue al menos un compromiso antes de bloquear el plan.",
            status_code=409,
        )
    plan.status = "locked"
    plan.locked_at = datetime.now(UTC)
    write_audit_event(
        session,
        entity_type="weekly_plan",
        entity_id=plan.id,
        action="lock",
        before={"status": "draft"},
        after={"status": "locked", "locked_at": plan.locked_at},
        correlation_id=correlation_id,
    )
    session.commit()
    return repository.get_weekly_plan(session, schedule.id, plan.id) or plan


def update_commitment(
    session: Session,
    schedule_id: UUID,
    commitment_id: UUID,
    data: CommitmentUpdate,
    correlation_id: UUID,
) -> WeeklyCommitment:
    schedule = require_schedule(session, schedule_id, for_update=True)
    commitment = repository.get_commitment(session, schedule.id, commitment_id)
    if commitment is None:
        raise DomainError("COMMITMENT_NOT_FOUND", "No se encontró el compromiso.", status_code=404)
    plan = repository.get_weekly_plan(
        session, schedule.id, commitment.weekly_plan_id, for_update=True
    )
    if plan is None:
        raise DomainError("WEEKLY_PLAN_NOT_FOUND", "No se encontró el plan semanal.", status_code=404)
    commitment = repository.get_commitment(session, schedule.id, commitment_id)
    if commitment is None or commitment.weekly_plan_id != plan.id:
        raise DomainError("COMMITMENT_NOT_FOUND", "No se encontró el compromiso.", status_code=404)
    if plan.status == "draft" and data.status != "withdrawn":
        raise DomainError(
            "WEEKLY_PLAN_NOT_LOCKED",
            "Bloquee el plan antes de registrar el resultado del compromiso.",
            status_code=409,
        )
    if plan.status == "locked" and data.status not in {"completed", "not_completed"}:
        raise DomainError(
            "WEEKLY_PLAN_LOCKED",
            "Un compromiso bloqueado solo puede marcarse completado o no completado.",
            status_code=409,
        )
    before = _commitment_snapshot(commitment)
    commitment.status = data.status
    commitment.failure_reason = data.failure_reason
    if data.notes is not None:
        commitment.notes = data.notes.strip() or None
    write_audit_event(
        session,
        entity_type="weekly_commitment",
        entity_id=commitment.id,
        action="update",
        before=before,
        after=_commitment_snapshot(commitment),
        correlation_id=correlation_id,
    )
    session.commit()
    return commitment


def delete_commitment(
    session: Session,
    schedule_id: UUID,
    commitment_id: UUID,
    correlation_id: UUID,
) -> None:
    schedule = require_schedule(session, schedule_id, for_update=True)
    commitment = repository.get_commitment(session, schedule.id, commitment_id)
    if commitment is None:
        raise DomainError("COMMITMENT_NOT_FOUND", "No se encontró el compromiso.", status_code=404)
    plan = repository.get_weekly_plan(
        session,
        schedule.id,
        commitment.weekly_plan_id,
        for_update=True,
    )
    commitment = repository.get_commitment(session, schedule.id, commitment_id)
    if commitment is None:
        raise DomainError("COMMITMENT_NOT_FOUND", "No se encontró el compromiso.", status_code=404)
    if plan is None or plan.status == "locked":
        raise DomainError(
            "WEEKLY_PLAN_LOCKED",
            "No se puede eliminar un compromiso de un plan bloqueado.",
            status_code=409,
        )
    before = _commitment_snapshot(commitment)
    session.delete(commitment)
    write_audit_event(
        session,
        entity_type="weekly_commitment",
        entity_id=commitment.id,
        action="delete",
        before=before,
        after=None,
        correlation_id=correlation_id,
    )
    session.commit()


def ppc_summary(session: Session, schedule_id: UUID) -> list[dict]:
    schedule = require_schedule(session, schedule_id)
    result = []
    for plan in repository.list_weekly_plans(session, schedule.id):
        if plan.status != "locked":
            continue
        completed = sum(item.status == "completed" for item in plan.commitments)
        not_completed = sum(item.status == "not_completed" for item in plan.commitments)
        result.append(
            {
                "weekly_plan_id": plan.id,
                "week_start": plan.week_start,
                "completed": completed,
                "not_completed": not_completed,
                "ppc_percent": calculate_ppc(completed, not_completed),
            }
        )
    return result
