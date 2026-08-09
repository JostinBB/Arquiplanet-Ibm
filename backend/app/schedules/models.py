from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import ArchiveMixin, Base, TimestampMixin, VersionMixin


TECHNICAL_QUANTITY = Numeric(18, 6)
PERCENTAGE = Numeric(7, 2)


class WorkCalendar(Base, TimestampMixin, ArchiveMixin, VersionMixin):
    __tablename__ = "work_calendars"
    __table_args__ = (
        UniqueConstraint("project_id", "name", name="uq_work_calendars_project_name"),
        CheckConstraint("hours_per_day > 0", name="ck_work_calendars_hours_positive"),
        Index(
            "uq_work_calendars_default_project",
            "project_id",
            unique=True,
            postgresql_where=text("is_default"),
            sqlite_where=text("is_default = 1"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    hours_per_day: Mapped[Decimal] = mapped_column(
        TECHNICAL_QUANTITY, default=Decimal("8.000000")
    )
    timezone: Mapped[str] = mapped_column(String(64), default="America/Guayaquil")
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)

    weekdays: Mapped[list["WorkCalendarWeekday"]] = relationship(
        back_populates="calendar",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WorkCalendarWeekday.weekday",
    )
    exceptions: Mapped[list["WorkCalendarException"]] = relationship(
        back_populates="calendar",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WorkCalendarException.exception_date",
    )


class WorkCalendarWeekday(Base):
    __tablename__ = "work_calendar_weekdays"
    __table_args__ = (
        CheckConstraint("weekday >= 0 AND weekday <= 6", name="ck_work_calendar_weekday_range"),
    )

    calendar_id: Mapped[UUID] = mapped_column(
        ForeignKey("work_calendars.id", ondelete="CASCADE"), primary_key=True
    )
    weekday: Mapped[int] = mapped_column(Integer, primary_key=True)
    is_working: Mapped[bool] = mapped_column(Boolean, default=False)

    calendar: Mapped[WorkCalendar] = relationship(back_populates="weekdays")


class WorkCalendarException(Base, TimestampMixin):
    __tablename__ = "work_calendar_exceptions"
    __table_args__ = (
        UniqueConstraint("calendar_id", "exception_date", name="uq_work_calendar_exception_date"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    calendar_id: Mapped[UUID] = mapped_column(
        ForeignKey("work_calendars.id", ondelete="CASCADE"), index=True
    )
    exception_date: Mapped[date] = mapped_column(Date)
    is_working: Mapped[bool] = mapped_column(Boolean)
    description: Mapped[str] = mapped_column(String(255))

    calendar: Mapped[WorkCalendar] = relationship(back_populates="exceptions")


class Schedule(Base, TimestampMixin, ArchiveMixin, VersionMixin):
    __tablename__ = "schedules"
    __table_args__ = (
        CheckConstraint(
            "status IN ('draft', 'active', 'completed', 'archived')",
            name="ck_schedules_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    budget_id: Mapped[UUID] = mapped_column(
        ForeignKey("budgets.id", ondelete="CASCADE"), unique=True, index=True
    )
    work_calendar_id: Mapped[UUID] = mapped_column(
        ForeignKey("work_calendars.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    start_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)

    activities: Mapped[list["ScheduleActivity"]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ScheduleActivity.sort_order",
    )
    baselines: Mapped[list["ScheduleBaseline"]] = relationship(
        back_populates="schedule",
        order_by="ScheduleBaseline.number",
    )
    weekly_plans: Mapped[list["WeeklyPlan"]] = relationship(
        back_populates="schedule",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WeeklyPlan.week_start",
    )


class ScheduleActivity(Base, TimestampMixin, VersionMixin):
    __tablename__ = "schedule_activities"
    __table_args__ = (
        UniqueConstraint("schedule_id", "wbs_code", name="uq_schedule_activity_wbs"),
        CheckConstraint(
            "activity_type IN ('activity', 'milestone')",
            name="ck_schedule_activities_type",
        ),
        CheckConstraint(
            "status IN ('planned', 'in_progress', 'completed')",
            name="ck_schedule_activities_status",
        ),
        CheckConstraint(
            "duration_source IN ('productivity', 'manual', 'missing', 'milestone')",
            name="ck_schedule_activities_duration_source",
        ),
        CheckConstraint(
            "planned_quantity IS NULL OR planned_quantity >= 0",
            name="ck_schedule_activities_quantity_nonnegative",
        ),
        CheckConstraint(
            "daily_productivity IS NULL OR daily_productivity > 0",
            name="ck_schedule_activities_productivity_positive",
        ),
        CheckConstraint("crews > 0", name="ck_schedule_activities_crews_positive"),
        CheckConstraint(
            "duration_days IS NULL OR duration_days >= 0",
            name="ck_schedule_activities_duration_nonnegative",
        ),
        CheckConstraint(
            "(duration_source = 'missing' AND duration_days IS NULL AND activity_type = 'activity') OR "
            "(duration_source IN ('productivity', 'manual') AND duration_days > 0 "
            "AND activity_type = 'activity') OR "
            "(duration_source = 'milestone' AND duration_days = 0 "
            "AND activity_type = 'milestone')",
            name="ck_schedule_activities_duration_consistency",
        ),
        CheckConstraint(
            "total_float_days IS NULL OR total_float_days >= 0",
            name="ck_schedule_activities_float_nonnegative",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    schedule_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedules.id", ondelete="CASCADE"), index=True
    )
    work_calendar_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("work_calendars.id", ondelete="RESTRICT"), index=True
    )
    parent_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="CASCADE"), index=True
    )
    wbs_code: Mapped[str] = mapped_column(String(80))
    name: Mapped[str] = mapped_column(String(255))
    activity_type: Mapped[str] = mapped_column(String(20), default="activity")
    planned_start: Mapped[date | None] = mapped_column(Date)
    planned_finish: Mapped[date | None] = mapped_column(Date)
    duration_days: Mapped[int | None] = mapped_column(Integer)
    planned_quantity: Mapped[Decimal | None] = mapped_column(TECHNICAL_QUANTITY)
    daily_productivity: Mapped[Decimal | None] = mapped_column(TECHNICAL_QUANTITY)
    crews: Mapped[int] = mapped_column(Integer, default=1)
    duration_source: Mapped[str] = mapped_column(String(20), default="missing")
    early_start: Mapped[date | None] = mapped_column(Date)
    early_finish: Mapped[date | None] = mapped_column(Date)
    late_start: Mapped[date | None] = mapped_column(Date)
    late_finish: Mapped[date | None] = mapped_column(Date)
    total_float_days: Mapped[int | None] = mapped_column(Integer)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(20), default="planned")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    schedule: Mapped[Schedule] = relationship(back_populates="activities")
    budget_items: Mapped[list["ScheduleActivityBudgetItem"]] = relationship(
        back_populates="activity",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    predecessor_links: Mapped[list["ScheduleDependency"]] = relationship(
        foreign_keys="ScheduleDependency.successor_id",
        back_populates="successor",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    successor_links: Mapped[list["ScheduleDependency"]] = relationship(
        foreign_keys="ScheduleDependency.predecessor_id",
        back_populates="predecessor",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class ScheduleActivityBudgetItem(Base):
    __tablename__ = "schedule_activity_budget_items"
    __table_args__ = (
        CheckConstraint("allocated_quantity > 0", name="ck_schedule_allocations_quantity_positive"),
    )

    activity_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="CASCADE"), primary_key=True
    )
    budget_item_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_items.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    allocated_quantity: Mapped[Decimal] = mapped_column(TECHNICAL_QUANTITY)

    activity: Mapped[ScheduleActivity] = relationship(back_populates="budget_items")


class ScheduleDependency(Base, TimestampMixin):
    __tablename__ = "schedule_dependencies"
    __table_args__ = (
        CheckConstraint(
            "dependency_type IN ('FS', 'SS', 'FF', 'SF')",
            name="ck_schedule_dependencies_type",
        ),
        CheckConstraint("predecessor_id <> successor_id", name="ck_schedule_dependencies_not_self"),
        UniqueConstraint(
            "predecessor_id", "successor_id", name="uq_schedule_dependency_pair"
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    predecessor_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="CASCADE"), index=True
    )
    successor_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="CASCADE"), index=True
    )
    dependency_type: Mapped[str] = mapped_column(String(2), default="FS")
    lag_days: Mapped[int] = mapped_column(Integer, default=0)

    predecessor: Mapped[ScheduleActivity] = relationship(
        foreign_keys=[predecessor_id], back_populates="successor_links"
    )
    successor: Mapped[ScheduleActivity] = relationship(
        foreign_keys=[successor_id], back_populates="predecessor_links"
    )


class ScheduleBaseline(Base):
    __tablename__ = "schedule_baselines"
    __table_args__ = (
        UniqueConstraint("schedule_id", "number", name="uq_schedule_baseline_number"),
        CheckConstraint("number > 0", name="ck_schedule_baseline_number_positive"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    schedule_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedules.id", ondelete="CASCADE"), index=True
    )
    number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(255))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    schedule: Mapped[Schedule] = relationship(back_populates="baselines")
    activities: Mapped[list["ScheduleBaselineActivity"]] = relationship(
        back_populates="baseline",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ScheduleBaselineActivity.wbs_code",
    )


class ScheduleBaselineActivity(Base):
    __tablename__ = "schedule_baseline_activities"

    baseline_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_baselines.id", ondelete="CASCADE"), primary_key=True
    )
    # Snapshot identity only: keeping a live FK would erase baseline history if
    # the mutable draft activity is deleted later.
    activity_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    wbs_code: Mapped[str] = mapped_column(String(80))
    activity_name: Mapped[str] = mapped_column(String(255))
    planned_start: Mapped[date | None] = mapped_column(Date)
    planned_finish: Mapped[date | None] = mapped_column(Date)
    duration_days: Mapped[int | None] = mapped_column(Integer)
    planned_quantity: Mapped[Decimal | None] = mapped_column(TECHNICAL_QUANTITY)

    baseline: Mapped[ScheduleBaseline] = relationship(back_populates="activities")


class ScheduleProgressEntry(Base, TimestampMixin):
    __tablename__ = "schedule_progress_entries"
    __table_args__ = (
        CheckConstraint(
            "cumulative_quantity >= 0", name="ck_schedule_progress_quantity_nonnegative"
        ),
        CheckConstraint(
            "cumulative_percent >= 0 AND cumulative_percent <= 100",
            name="ck_schedule_progress_percent_range",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    activity_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="CASCADE"), index=True
    )
    entry_date: Mapped[date] = mapped_column(Date)
    cumulative_quantity: Mapped[Decimal] = mapped_column(TECHNICAL_QUANTITY)
    cumulative_percent: Mapped[Decimal] = mapped_column(PERCENTAGE)
    observation: Mapped[str | None] = mapped_column(Text)
    supersedes_entry_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("schedule_progress_entries.id", ondelete="CASCADE"), unique=True
    )


class ScheduleConstraint(Base, TimestampMixin):
    __tablename__ = "schedule_constraints"
    __table_args__ = (
        CheckConstraint(
            "status IN ('open', 'released')", name="ck_schedule_constraints_status"
        ),
        CheckConstraint(
            "(status = 'open' AND released_on IS NULL) OR "
            "(status = 'released' AND released_on IS NOT NULL)",
            name="ck_schedule_constraints_release_date",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    activity_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="CASCADE"), index=True
    )
    constraint_type: Mapped[str] = mapped_column(String(50), index=True)
    description: Mapped[str] = mapped_column(Text)
    responsible: Mapped[str] = mapped_column(String(255))
    required_by: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    released_on: Mapped[date | None] = mapped_column(Date)


class WeeklyPlan(Base, TimestampMixin):
    __tablename__ = "weekly_plans"
    __table_args__ = (
        UniqueConstraint("schedule_id", "week_start", name="uq_weekly_plan_start"),
        CheckConstraint(
            "status IN ('draft', 'locked')", name="ck_weekly_plans_status"
        ),
        CheckConstraint(
            "(status = 'draft' AND locked_at IS NULL) OR "
            "(status = 'locked' AND locked_at IS NOT NULL)",
            name="ck_weekly_plans_lock_consistency",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    schedule_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedules.id", ondelete="CASCADE"), index=True
    )
    week_start: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    notes: Mapped[str | None] = mapped_column(Text)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    schedule: Mapped[Schedule] = relationship(back_populates="weekly_plans")
    commitments: Mapped[list["WeeklyCommitment"]] = relationship(
        back_populates="weekly_plan",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class WeeklyCommitment(Base, TimestampMixin):
    __tablename__ = "weekly_commitments"
    __table_args__ = (
        UniqueConstraint("weekly_plan_id", "activity_id", name="uq_weekly_commitment_activity"),
        CheckConstraint(
            "status IN ('planned', 'completed', 'not_completed', 'withdrawn')",
            name="ck_weekly_commitments_status",
        ),
        CheckConstraint(
            "committed_quantity IS NULL OR committed_quantity >= 0",
            name="ck_weekly_commitments_quantity_nonnegative",
        ),
        CheckConstraint(
            "(status = 'not_completed' AND failure_reason IS NOT NULL) OR "
            "(status <> 'not_completed' AND failure_reason IS NULL)",
            name="ck_weekly_commitments_failure_reason",
        ),
        CheckConstraint(
            "failure_reason IS NULL OR failure_reason IN "
            "('materiales', 'mano_de_obra', 'equipos', 'informacion', "
            "'prerrequisito', 'clima', 'calidad', 'otro')",
            name="ck_weekly_commitments_failure_reason_catalog",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    weekly_plan_id: Mapped[UUID] = mapped_column(
        ForeignKey("weekly_plans.id", ondelete="CASCADE"), index=True
    )
    activity_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="CASCADE"), index=True
    )
    committed_quantity: Mapped[Decimal | None] = mapped_column(TECHNICAL_QUANTITY)
    status: Mapped[str] = mapped_column(String(20), default="planned", index=True)
    failure_reason: Mapped[str | None] = mapped_column(String(80))
    notes: Mapped[str | None] = mapped_column(Text)

    weekly_plan: Mapped[WeeklyPlan] = relationship(back_populates="commitments")
