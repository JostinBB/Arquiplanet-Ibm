"""add normalized schedules and last planner

Revision ID: 0007
Revises: 0006
Create Date: 2026-08-04 00:00:00.000000
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "work_calendars",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("hours_per_day", sa.Numeric(18, 6), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        *_timestamps(),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.CheckConstraint("hours_per_day > 0", name="ck_work_calendars_hours_positive"),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("project_id", "name", name="uq_work_calendars_project_name"),
    )
    op.create_index("ix_work_calendars_project_id", "work_calendars", ["project_id"])
    op.create_index(
        "uq_work_calendars_default_project",
        "work_calendars",
        ["project_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
        sqlite_where=sa.text("is_default = 1"),
    )

    op.create_table(
        "work_calendar_weekdays",
        sa.Column("calendar_id", sa.Uuid(), nullable=False),
        sa.Column("weekday", sa.Integer(), nullable=False),
        sa.Column("is_working", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.CheckConstraint(
            "weekday >= 0 AND weekday <= 6", name="ck_work_calendar_weekday_range"
        ),
        sa.ForeignKeyConstraint(
            ["calendar_id"], ["work_calendars.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("calendar_id", "weekday"),
    )

    op.create_table(
        "work_calendar_exceptions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("calendar_id", sa.Uuid(), nullable=False),
        sa.Column("exception_date", sa.Date(), nullable=False),
        sa.Column("is_working", sa.Boolean(), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        *_timestamps(),
        sa.ForeignKeyConstraint(
            ["calendar_id"], ["work_calendars.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "calendar_id", "exception_date", name="uq_work_calendar_exception_date"
        ),
    )
    op.create_index(
        "ix_work_calendar_exceptions_calendar_id",
        "work_calendar_exceptions",
        ["calendar_id"],
    )

    op.create_table(
        "schedules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("budget_id", sa.Uuid(), nullable=False),
        sa.Column("work_calendar_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        *_timestamps(),
        sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'completed', 'archived')",
            name="ck_schedules_status",
        ),
        sa.ForeignKeyConstraint(["budget_id"], ["budgets.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["work_calendar_id"], ["work_calendars.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("budget_id"),
    )
    op.create_index("ix_schedules_budget_id", "schedules", ["budget_id"], unique=True)
    op.create_index("ix_schedules_work_calendar_id", "schedules", ["work_calendar_id"])
    op.create_index("ix_schedules_status", "schedules", ["status"])

    op.create_table(
        "schedule_activities",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("parent_id", sa.Uuid(), nullable=True),
        sa.Column("wbs_code", sa.String(80), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("activity_type", sa.String(20), nullable=False, server_default="activity"),
        sa.Column("planned_start", sa.Date(), nullable=True),
        sa.Column("planned_finish", sa.Date(), nullable=True),
        sa.Column("duration_days", sa.Integer(), nullable=True),
        sa.Column("planned_quantity", sa.Numeric(18, 6), nullable=True),
        sa.Column("daily_productivity", sa.Numeric(18, 6), nullable=True),
        sa.Column("crews", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("duration_source", sa.String(20), nullable=False, server_default="missing"),
        sa.Column("early_start", sa.Date(), nullable=True),
        sa.Column("early_finish", sa.Date(), nullable=True),
        sa.Column("late_start", sa.Date(), nullable=True),
        sa.Column("late_finish", sa.Date(), nullable=True),
        sa.Column("total_float_days", sa.Integer(), nullable=True),
        sa.Column("is_critical", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(20), nullable=False, server_default="planned"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "activity_type IN ('activity', 'milestone')",
            name="ck_schedule_activities_type",
        ),
        sa.CheckConstraint(
            "status IN ('planned', 'in_progress', 'completed')",
            name="ck_schedule_activities_status",
        ),
        sa.CheckConstraint(
            "duration_source IN ('productivity', 'manual', 'missing', 'milestone')",
            name="ck_schedule_activities_duration_source",
        ),
        sa.CheckConstraint(
            "planned_quantity IS NULL OR planned_quantity >= 0",
            name="ck_schedule_activities_quantity_nonnegative",
        ),
        sa.CheckConstraint(
            "daily_productivity IS NULL OR daily_productivity > 0",
            name="ck_schedule_activities_productivity_positive",
        ),
        sa.CheckConstraint("crews > 0", name="ck_schedule_activities_crews_positive"),
        sa.CheckConstraint(
            "duration_days IS NULL OR duration_days >= 0",
            name="ck_schedule_activities_duration_nonnegative",
        ),
        sa.CheckConstraint(
            "(duration_source = 'missing' AND duration_days IS NULL AND activity_type = 'activity') OR "
            "(duration_source IN ('productivity', 'manual') AND duration_days > 0 "
            "AND activity_type = 'activity') OR "
            "(duration_source = 'milestone' AND duration_days = 0 "
            "AND activity_type = 'milestone')",
            name="ck_schedule_activities_duration_consistency",
        ),
        sa.CheckConstraint(
            "total_float_days IS NULL OR total_float_days >= 0",
            name="ck_schedule_activities_float_nonnegative",
        ),
        sa.ForeignKeyConstraint(["schedule_id"], ["schedules.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(
            ["parent_id"], ["schedule_activities.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("schedule_id", "wbs_code", name="uq_schedule_activity_wbs"),
    )
    for column in ("schedule_id", "parent_id"):
        op.create_index(f"ix_schedule_activities_{column}", "schedule_activities", [column])

    op.create_table(
        "schedule_activity_budget_items",
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("budget_item_id", sa.Uuid(), nullable=False),
        sa.Column("allocated_quantity", sa.Numeric(18, 6), nullable=False),
        sa.CheckConstraint(
            "allocated_quantity > 0", name="ck_schedule_allocations_quantity_positive"
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["schedule_activities.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["budget_item_id"], ["budget_items.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("activity_id", "budget_item_id"),
    )
    op.create_index(
        "ix_schedule_activity_budget_items_budget_item_id",
        "schedule_activity_budget_items",
        ["budget_item_id"],
    )

    op.create_table(
        "schedule_dependencies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("predecessor_id", sa.Uuid(), nullable=False),
        sa.Column("successor_id", sa.Uuid(), nullable=False),
        sa.Column("dependency_type", sa.String(2), nullable=False, server_default="FS"),
        sa.Column("lag_days", sa.Integer(), nullable=False, server_default="0"),
        *_timestamps(),
        sa.CheckConstraint(
            "dependency_type IN ('FS', 'SS', 'FF', 'SF')",
            name="ck_schedule_dependencies_type",
        ),
        sa.CheckConstraint(
            "predecessor_id <> successor_id", name="ck_schedule_dependencies_not_self"
        ),
        sa.ForeignKeyConstraint(
            ["predecessor_id"], ["schedule_activities.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["successor_id"], ["schedule_activities.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "predecessor_id", "successor_id", name="uq_schedule_dependency_pair"
        ),
    )
    op.create_index(
        "ix_schedule_dependencies_predecessor_id",
        "schedule_dependencies",
        ["predecessor_id"],
    )
    op.create_index(
        "ix_schedule_dependencies_successor_id",
        "schedule_dependencies",
        ["successor_id"],
    )

    op.create_table(
        "schedule_baselines",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("number > 0", name="ck_schedule_baseline_number_positive"),
        sa.ForeignKeyConstraint(["schedule_id"], ["schedules.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("schedule_id", "number", name="uq_schedule_baseline_number"),
    )
    op.create_index("ix_schedule_baselines_schedule_id", "schedule_baselines", ["schedule_id"])

    op.create_table(
        "schedule_baseline_activities",
        sa.Column("baseline_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("wbs_code", sa.String(80), nullable=False),
        sa.Column("activity_name", sa.String(255), nullable=False),
        sa.Column("planned_start", sa.Date(), nullable=True),
        sa.Column("planned_finish", sa.Date(), nullable=True),
        sa.Column("duration_days", sa.Integer(), nullable=True),
        sa.Column("planned_quantity", sa.Numeric(18, 6), nullable=True),
        sa.ForeignKeyConstraint(
            ["baseline_id"], ["schedule_baselines.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("baseline_id", "activity_id"),
    )

    op.create_table(
        "schedule_progress_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("cumulative_quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("cumulative_percent", sa.Numeric(7, 2), nullable=False),
        sa.Column("observation", sa.Text(), nullable=True),
        sa.Column("supersedes_entry_id", sa.Uuid(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "cumulative_quantity >= 0", name="ck_schedule_progress_quantity_nonnegative"
        ),
        sa.CheckConstraint(
            "cumulative_percent >= 0 AND cumulative_percent <= 100",
            name="ck_schedule_progress_percent_range",
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["schedule_activities.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["supersedes_entry_id"], ["schedule_progress_entries.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("supersedes_entry_id"),
    )
    op.create_index(
        "ix_schedule_progress_entries_activity_id",
        "schedule_progress_entries",
        ["activity_id"],
    )

    op.create_table(
        "schedule_constraints",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("constraint_type", sa.String(50), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("responsible", sa.String(255), nullable=False),
        sa.Column("required_by", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="open"),
        sa.Column("released_on", sa.Date(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('open', 'released')", name="ck_schedule_constraints_status"
        ),
        sa.CheckConstraint(
            "(status = 'open' AND released_on IS NULL) OR "
            "(status = 'released' AND released_on IS NOT NULL)",
            name="ck_schedule_constraints_release_date",
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["schedule_activities.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_schedule_constraints_activity_id", "schedule_constraints", ["activity_id"]
    )
    op.create_index(
        "ix_schedule_constraints_constraint_type",
        "schedule_constraints",
        ["constraint_type"],
    )
    op.create_index("ix_schedule_constraints_status", "schedule_constraints", ["status"])

    op.create_table(
        "weekly_plans",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("week_start", sa.Date(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('draft', 'locked')", name="ck_weekly_plans_status"
        ),
        sa.CheckConstraint(
            "(status = 'draft' AND locked_at IS NULL) OR "
            "(status = 'locked' AND locked_at IS NOT NULL)",
            name="ck_weekly_plans_lock_consistency",
        ),
        sa.ForeignKeyConstraint(["schedule_id"], ["schedules.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("schedule_id", "week_start", name="uq_weekly_plan_start"),
    )
    op.create_index("ix_weekly_plans_schedule_id", "weekly_plans", ["schedule_id"])
    op.create_index("ix_weekly_plans_status", "weekly_plans", ["status"])

    op.create_table(
        "weekly_commitments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("weekly_plan_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("committed_quantity", sa.Numeric(18, 6), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="planned"),
        sa.Column("failure_reason", sa.String(80), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "status IN ('planned', 'completed', 'not_completed', 'withdrawn')",
            name="ck_weekly_commitments_status",
        ),
        sa.CheckConstraint(
            "committed_quantity IS NULL OR committed_quantity >= 0",
            name="ck_weekly_commitments_quantity_nonnegative",
        ),
        sa.CheckConstraint(
            "(status = 'not_completed' AND failure_reason IS NOT NULL) OR "
            "(status <> 'not_completed' AND failure_reason IS NULL)",
            name="ck_weekly_commitments_failure_reason",
        ),
        sa.CheckConstraint(
            "failure_reason IS NULL OR failure_reason IN "
            "('materiales', 'mano_de_obra', 'equipos', 'informacion', "
            "'prerrequisito', 'clima', 'calidad', 'otro')",
            name="ck_weekly_commitments_failure_reason_catalog",
        ),
        sa.ForeignKeyConstraint(
            ["weekly_plan_id"], ["weekly_plans.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["schedule_activities.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "weekly_plan_id", "activity_id", name="uq_weekly_commitment_activity"
        ),
    )
    op.create_index(
        "ix_weekly_commitments_weekly_plan_id",
        "weekly_commitments",
        ["weekly_plan_id"],
    )
    op.create_index(
        "ix_weekly_commitments_activity_id", "weekly_commitments", ["activity_id"]
    )
    op.create_index("ix_weekly_commitments_status", "weekly_commitments", ["status"])


def downgrade() -> None:
    op.drop_table("weekly_commitments")
    op.drop_table("weekly_plans")
    op.drop_table("schedule_constraints")
    op.drop_table("schedule_progress_entries")
    op.drop_table("schedule_baseline_activities")
    op.drop_table("schedule_baselines")
    op.drop_table("schedule_dependencies")
    op.drop_table("schedule_activity_budget_items")
    op.drop_table("schedule_activities")
    op.drop_table("schedules")
    op.drop_table("work_calendar_exceptions")
    op.drop_table("work_calendar_weekdays")
    op.drop_table("work_calendars")
