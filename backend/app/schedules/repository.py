from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.budgets.models import Budget, BudgetItem, BudgetSection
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
)


@dataclass(frozen=True, slots=True)
class ScheduleSnapshotBatch:
    budgets: list[Budget]
    activities: list[ScheduleActivity]
    allocations: list[ScheduleActivityBudgetItem]
    dependencies: list[ScheduleDependency]
    baselines: list[ScheduleBaseline]
    baseline_activities: list[ScheduleBaselineActivity]
    progress: list[ScheduleProgressEntry]
    constraints: list[ScheduleConstraint]
    weekly_plans: list[WeeklyPlan]
    commitments: list[WeeklyCommitment]


def get_calendar(
    session: Session, calendar_id: UUID, *, for_update: bool = False
) -> WorkCalendar | None:
    statement = (
        select(WorkCalendar)
        .where(WorkCalendar.id == calendar_id)
        .options(
            selectinload(WorkCalendar.weekdays),
            selectinload(WorkCalendar.exceptions),
        )
    )
    if for_update:
        statement = statement.with_for_update(of=WorkCalendar).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def list_calendars(session: Session, project_id: UUID | None = None) -> list[WorkCalendar]:
    statement = (
        select(WorkCalendar)
        .where(WorkCalendar.archived_at.is_(None))
        .options(
            selectinload(WorkCalendar.weekdays),
            selectinload(WorkCalendar.exceptions),
        )
    )
    if project_id is not None:
        statement = statement.where(WorkCalendar.project_id == project_id)
    return list(
        session.scalars(
            statement.order_by(WorkCalendar.project_id, WorkCalendar.name, WorkCalendar.id)
        ).all()
    )


def default_calendar(session: Session, project_id: UUID) -> WorkCalendar | None:
    return session.scalar(
        select(WorkCalendar)
        .where(
            WorkCalendar.project_id == project_id,
            WorkCalendar.is_default.is_(True),
            WorkCalendar.archived_at.is_(None),
        )
        .options(
            selectinload(WorkCalendar.weekdays),
            selectinload(WorkCalendar.exceptions),
        )
    )


def get_schedule(
    session: Session, schedule_id: UUID, *, for_update: bool = False
) -> Schedule | None:
    statement = select(Schedule).where(Schedule.id == schedule_id)
    if for_update:
        statement = statement.with_for_update(of=Schedule).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def schedule_for_budget(session: Session, budget_id: UUID) -> Schedule | None:
    return session.scalar(select(Schedule).where(Schedule.budget_id == budget_id))


def list_schedules(
    session: Session,
    *,
    project_id: UUID | None = None,
    budget_id: UUID | None = None,
    work_calendar_id: UUID | None = None,
    include_archived: bool = False,
    for_update: bool = False,
    limit: int | None = None,
    offset: int = 0,
) -> list[Schedule]:
    statement = select(Schedule)
    if not include_archived:
        statement = statement.where(Schedule.archived_at.is_(None))
    if budget_id is not None:
        statement = statement.where(Schedule.budget_id == budget_id)
    if work_calendar_id is not None:
        statement = statement.where(Schedule.work_calendar_id == work_calendar_id)
    if project_id is not None:
        statement = statement.join(Budget, Budget.id == Schedule.budget_id).where(
            Budget.project_id == project_id
        )
    if for_update:
        statement = statement.order_by(Schedule.id).with_for_update(of=Schedule)
    else:
        statement = statement.order_by(Schedule.created_at, Schedule.id)
    if limit is not None:
        statement = statement.limit(limit)
    if offset:
        statement = statement.offset(offset)
    return list(session.scalars(statement).all())


def load_schedule_snapshot_batch(
    session: Session,
    schedules: list[Schedule],
) -> ScheduleSnapshotBatch:
    """Load every collection required by ScheduleRead in a bounded query set."""
    if not schedules:
        return ScheduleSnapshotBatch([], [], [], [], [], [], [], [], [], [])

    schedule_ids = [schedule.id for schedule in schedules]
    budget_ids = [schedule.budget_id for schedule in schedules]
    budgets = list(
        session.scalars(select(Budget).where(Budget.id.in_(budget_ids))).all()
    )
    activities = list(
        session.scalars(
            select(ScheduleActivity)
            .where(ScheduleActivity.schedule_id.in_(schedule_ids))
            .order_by(
                ScheduleActivity.schedule_id,
                ScheduleActivity.sort_order,
                ScheduleActivity.created_at,
                ScheduleActivity.id,
            )
        ).all()
    )
    allocations = list(
        session.scalars(
            select(ScheduleActivityBudgetItem)
            .join(
                ScheduleActivity,
                ScheduleActivity.id == ScheduleActivityBudgetItem.activity_id,
            )
            .where(ScheduleActivity.schedule_id.in_(schedule_ids))
            .order_by(
                ScheduleActivity.schedule_id,
                ScheduleActivity.sort_order,
                ScheduleActivityBudgetItem.budget_item_id,
            )
        ).all()
    )
    dependencies = list(
        session.scalars(
            select(ScheduleDependency)
            .join(
                ScheduleActivity,
                ScheduleActivity.id == ScheduleDependency.predecessor_id,
            )
            .where(ScheduleActivity.schedule_id.in_(schedule_ids))
            .order_by(
                ScheduleActivity.schedule_id,
                ScheduleDependency.created_at,
                ScheduleDependency.id,
            )
        ).all()
    )
    baselines = list(
        session.scalars(
            select(ScheduleBaseline)
            .where(ScheduleBaseline.schedule_id.in_(schedule_ids))
            .order_by(ScheduleBaseline.schedule_id, ScheduleBaseline.number)
        ).all()
    )
    baseline_activities = list(
        session.scalars(
            select(ScheduleBaselineActivity)
            .join(
                ScheduleBaseline,
                ScheduleBaseline.id == ScheduleBaselineActivity.baseline_id,
            )
            .where(ScheduleBaseline.schedule_id.in_(schedule_ids))
            .order_by(
                ScheduleBaseline.schedule_id,
                ScheduleBaseline.number,
                ScheduleBaselineActivity.wbs_code,
            )
        ).all()
    )
    progress = list(
        session.scalars(
            select(ScheduleProgressEntry)
            .join(
                ScheduleActivity,
                ScheduleActivity.id == ScheduleProgressEntry.activity_id,
            )
            .where(ScheduleActivity.schedule_id.in_(schedule_ids))
            .order_by(
                ScheduleActivity.schedule_id,
                ScheduleProgressEntry.created_at,
                ScheduleProgressEntry.id,
            )
        ).all()
    )
    constraints = list(
        session.scalars(
            select(ScheduleConstraint)
            .join(
                ScheduleActivity,
                ScheduleActivity.id == ScheduleConstraint.activity_id,
            )
            .where(ScheduleActivity.schedule_id.in_(schedule_ids))
            .order_by(
                ScheduleActivity.schedule_id,
                ScheduleConstraint.required_by,
                ScheduleConstraint.created_at,
            )
        ).all()
    )
    weekly_plans = list(
        session.scalars(
            select(WeeklyPlan)
            .where(WeeklyPlan.schedule_id.in_(schedule_ids))
            .order_by(WeeklyPlan.schedule_id, WeeklyPlan.week_start)
        ).all()
    )
    commitments = list(
        session.scalars(
            select(WeeklyCommitment)
            .join(WeeklyPlan, WeeklyPlan.id == WeeklyCommitment.weekly_plan_id)
            .where(WeeklyPlan.schedule_id.in_(schedule_ids))
            .order_by(
                WeeklyPlan.schedule_id,
                WeeklyPlan.week_start,
                WeeklyCommitment.id,
            )
        ).all()
    )
    return ScheduleSnapshotBatch(
        budgets=budgets,
        activities=activities,
        allocations=allocations,
        dependencies=dependencies,
        baselines=baselines,
        baseline_activities=baseline_activities,
        progress=progress,
        constraints=constraints,
        weekly_plans=weekly_plans,
        commitments=commitments,
    )


def list_budget_items(
    session: Session, budget_id: UUID, item_ids: list[UUID]
) -> list[BudgetItem]:
    return list(
        session.scalars(
            select(BudgetItem)
            .join(BudgetSection, BudgetSection.id == BudgetItem.section_id)
            .where(
                BudgetSection.budget_id == budget_id,
                BudgetItem.id.in_(item_ids),
            )
            .order_by(BudgetSection.sort_order, BudgetItem.sort_order, BudgetItem.id)
        ).all()
    )


def get_activity(
    session: Session,
    schedule_id: UUID,
    activity_id: UUID,
    *,
    for_update: bool = False,
) -> ScheduleActivity | None:
    statement = select(ScheduleActivity).where(
        ScheduleActivity.id == activity_id,
        ScheduleActivity.schedule_id == schedule_id,
    )
    if for_update:
        statement = statement.with_for_update(of=ScheduleActivity).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def list_activities(session: Session, schedule_id: UUID) -> list[ScheduleActivity]:
    return list(
        session.scalars(
            select(ScheduleActivity)
            .where(ScheduleActivity.schedule_id == schedule_id)
            .order_by(ScheduleActivity.sort_order, ScheduleActivity.created_at, ScheduleActivity.id)
        ).all()
    )


def list_allocations(
    session: Session, schedule_id: UUID
) -> list[ScheduleActivityBudgetItem]:
    return list(
        session.scalars(
            select(ScheduleActivityBudgetItem)
            .join(
                ScheduleActivity,
                ScheduleActivity.id == ScheduleActivityBudgetItem.activity_id,
            )
            .where(ScheduleActivity.schedule_id == schedule_id)
            .order_by(ScheduleActivity.sort_order, ScheduleActivityBudgetItem.budget_item_id)
        ).all()
    )


def list_dependencies(session: Session, schedule_id: UUID) -> list[ScheduleDependency]:
    predecessor = ScheduleActivity
    return list(
        session.scalars(
            select(ScheduleDependency)
            .join(predecessor, predecessor.id == ScheduleDependency.predecessor_id)
            .where(predecessor.schedule_id == schedule_id)
            .order_by(ScheduleDependency.created_at, ScheduleDependency.id)
        ).all()
    )


def get_dependency(
    session: Session, schedule_id: UUID, dependency_id: UUID
) -> ScheduleDependency | None:
    predecessor = ScheduleActivity
    return session.scalar(
        select(ScheduleDependency)
        .join(predecessor, predecessor.id == ScheduleDependency.predecessor_id)
        .where(
            predecessor.schedule_id == schedule_id,
            ScheduleDependency.id == dependency_id,
        )
    )


def list_baselines(session: Session, schedule_id: UUID) -> list[ScheduleBaseline]:
    return list(
        session.scalars(
            select(ScheduleBaseline)
            .where(ScheduleBaseline.schedule_id == schedule_id)
            .options(selectinload(ScheduleBaseline.activities))
            .order_by(ScheduleBaseline.number)
        ).all()
    )


def get_baseline(
    session: Session, schedule_id: UUID, baseline_id: UUID
) -> ScheduleBaseline | None:
    return session.scalar(
        select(ScheduleBaseline)
        .where(
            ScheduleBaseline.schedule_id == schedule_id,
            ScheduleBaseline.id == baseline_id,
        )
        .options(selectinload(ScheduleBaseline.activities))
    )


def next_baseline_number(session: Session, schedule_id: UUID) -> int:
    current = session.scalar(
        select(func.coalesce(func.max(ScheduleBaseline.number), 0)).where(
            ScheduleBaseline.schedule_id == schedule_id
        )
    )
    return int(current or 0) + 1


def list_progress(session: Session, schedule_id: UUID) -> list[ScheduleProgressEntry]:
    return list(
        session.scalars(
            select(ScheduleProgressEntry)
            .join(ScheduleActivity, ScheduleActivity.id == ScheduleProgressEntry.activity_id)
            .where(ScheduleActivity.schedule_id == schedule_id)
            .order_by(
                ScheduleProgressEntry.created_at,
                ScheduleProgressEntry.id,
            )
        ).all()
    )


def active_progress_history(
    session: Session,
    activity_id: UUID,
) -> list[ScheduleProgressEntry]:
    entries = list(
        session.scalars(
            select(ScheduleProgressEntry)
            .where(ScheduleProgressEntry.activity_id == activity_id)
            .order_by(
                ScheduleProgressEntry.created_at,
                ScheduleProgressEntry.id,
            )
        ).all()
    )
    superseded = {
        entry.supersedes_entry_id
        for entry in entries
        if entry.supersedes_entry_id is not None
    }
    return [entry for entry in entries if entry.id not in superseded]


def current_progress(
    session: Session, activity_id: UUID
) -> ScheduleProgressEntry | None:
    active = active_progress_history(session, activity_id)
    return active[-1] if active else None


def list_constraints(session: Session, schedule_id: UUID) -> list[ScheduleConstraint]:
    return list(
        session.scalars(
            select(ScheduleConstraint)
            .join(ScheduleActivity, ScheduleActivity.id == ScheduleConstraint.activity_id)
            .where(ScheduleActivity.schedule_id == schedule_id)
            .order_by(ScheduleConstraint.required_by, ScheduleConstraint.created_at)
        ).all()
    )


def get_constraint(
    session: Session,
    schedule_id: UUID,
    constraint_id: UUID,
    *,
    for_update: bool = False,
) -> ScheduleConstraint | None:
    statement = (
        select(ScheduleConstraint)
        .join(ScheduleActivity, ScheduleActivity.id == ScheduleConstraint.activity_id)
        .where(
            ScheduleActivity.schedule_id == schedule_id,
            ScheduleConstraint.id == constraint_id,
        )
    )
    if for_update:
        statement = statement.with_for_update(of=ScheduleConstraint).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def list_weekly_plans(session: Session, schedule_id: UUID) -> list[WeeklyPlan]:
    return list(
        session.scalars(
            select(WeeklyPlan)
            .where(WeeklyPlan.schedule_id == schedule_id)
            .options(selectinload(WeeklyPlan.commitments))
            .order_by(WeeklyPlan.week_start)
        ).all()
    )


def get_weekly_plan(
    session: Session, schedule_id: UUID, plan_id: UUID, *, for_update: bool = False
) -> WeeklyPlan | None:
    statement = (
        select(WeeklyPlan)
        .where(WeeklyPlan.schedule_id == schedule_id, WeeklyPlan.id == plan_id)
        .options(selectinload(WeeklyPlan.commitments))
    )
    if for_update:
        statement = statement.with_for_update(of=WeeklyPlan).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def get_commitment(
    session: Session, schedule_id: UUID, commitment_id: UUID
) -> WeeklyCommitment | None:
    return session.scalar(
        select(WeeklyCommitment)
        .join(WeeklyPlan, WeeklyPlan.id == WeeklyCommitment.weekly_plan_id)
        .where(
            WeeklyPlan.schedule_id == schedule_id,
            WeeklyCommitment.id == commitment_id,
        )
    )
