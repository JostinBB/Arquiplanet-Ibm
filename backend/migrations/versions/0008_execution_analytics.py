"""add daily execution ledger and activity calendars

Revision ID: 0008
Revises: 0007
Create Date: 2026-08-08 00:00:00.000000
"""
from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    with op.batch_alter_table("schedule_activities") as batch_op:
        batch_op.add_column(sa.Column("work_calendar_id", sa.Uuid(), nullable=True))
        batch_op.create_foreign_key(
            "fk_schedule_activities_work_calendar_id_work_calendars",
            "work_calendars",
            ["work_calendar_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index(
            "ix_schedule_activities_work_calendar_id", ["work_calendar_id"]
        )

    op.create_table(
        "daily_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("project_id", sa.Uuid(), nullable=False),
        sa.Column("schedule_id", sa.Uuid(), nullable=False),
        sa.Column("report_date", sa.Date(), nullable=False),
        sa.Column("responsible", sa.String(255), nullable=False),
        sa.Column("weather", sa.String(20), nullable=False),
        sa.Column("working_hours", sa.Numeric(18, 6), nullable=False),
        sa.Column("general_notes", sa.Text(), nullable=True),
        sa.Column("non_working_reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("corrects_report_id", sa.Uuid(), nullable=True),
        sa.Column("correction_reason", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        *_timestamps(),
        sa.Column("row_version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "weather IN ('despejado', 'nublado', 'lluvia', 'tormenta', 'otro')",
            name="ck_daily_reports_weather",
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'published', 'corrected')",
            name="ck_daily_reports_status",
        ),
        sa.CheckConstraint(
            "working_hours > 0", name="ck_daily_reports_working_hours_positive"
        ),
        sa.ForeignKeyConstraint(["project_id"], ["projects.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["schedule_id"], ["schedules.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["corrects_report_id"], ["daily_reports.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("corrects_report_id", name="uq_daily_reports_corrects_once"),
    )
    op.create_index("ix_daily_reports_project_id", "daily_reports", ["project_id"])
    op.create_index("ix_daily_reports_schedule_id", "daily_reports", ["schedule_id"])
    op.create_index("ix_daily_reports_report_date", "daily_reports", ["report_date"])
    op.create_index("ix_daily_reports_status", "daily_reports", ["status"])
    op.create_index(
        "uq_daily_reports_effective_schedule_date",
        "daily_reports",
        ["schedule_id", "report_date"],
        unique=True,
        postgresql_where=sa.text("status = 'published'"),
        sqlite_where=sa.text("status = 'published'"),
    )

    op.create_table(
        "daily_activity_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("daily_report_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("entry_status", sa.String(20), nullable=False),
        sa.Column("quantity_today", sa.Numeric(18, 6), nullable=False),
        sa.Column("work_hours", sa.Numeric(18, 6), nullable=False),
        sa.Column("crew_size", sa.Integer(), nullable=False),
        sa.Column("remaining_duration_days", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "entry_status IN ('worked', 'started', 'completed', 'suspended', 'not_worked')",
            name="ck_daily_activity_entries_status",
        ),
        sa.CheckConstraint(
            "quantity_today >= 0", name="ck_daily_activity_quantity_nonnegative"
        ),
        sa.CheckConstraint("work_hours >= 0", name="ck_daily_activity_hours_nonnegative"),
        sa.CheckConstraint("crew_size >= 0", name="ck_daily_activity_crew_nonnegative"),
        sa.CheckConstraint(
            "remaining_duration_days IS NULL OR remaining_duration_days >= 0",
            name="ck_daily_activity_remaining_nonnegative",
        ),
        sa.ForeignKeyConstraint(
            ["daily_report_id"], ["daily_reports.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["schedule_activities.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "daily_report_id", "activity_id", name="uq_daily_activity_report_activity"
        ),
    )
    op.create_index(
        "ix_daily_activity_entries_daily_report_id",
        "daily_activity_entries",
        ["daily_report_id"],
    )
    op.create_index(
        "ix_daily_activity_entries_activity_id",
        "daily_activity_entries",
        ["activity_id"],
    )

    op.create_table(
        "execution_cost_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("daily_report_id", sa.Uuid(), nullable=False),
        sa.Column("activity_id", sa.Uuid(), nullable=False),
        sa.Column("budget_item_id", sa.Uuid(), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("description", sa.String(255), nullable=False),
        sa.Column("quantity", sa.Numeric(18, 6), nullable=False),
        sa.Column("unit_cost_cents", sa.BigInteger(), nullable=False),
        sa.Column("total_cents", sa.BigInteger(), nullable=False),
        sa.Column("reference", sa.String(255), nullable=True),
        *_timestamps(),
        sa.CheckConstraint(
            "category IN ('labor', 'equipment', 'transport', 'subcontract', 'extra')",
            name="ck_execution_cost_entries_category",
        ),
        sa.CheckConstraint("quantity > 0", name="ck_execution_cost_quantity_positive"),
        sa.CheckConstraint(
            "unit_cost_cents >= 0", name="ck_execution_cost_unit_nonnegative"
        ),
        sa.CheckConstraint("total_cents >= 0", name="ck_execution_cost_total_nonnegative"),
        sa.ForeignKeyConstraint(
            ["daily_report_id"], ["daily_reports.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["activity_id"], ["schedule_activities.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["budget_item_id"], ["budget_items.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_execution_cost_entries_daily_report_id",
        "execution_cost_entries",
        ["daily_report_id"],
    )
    op.create_index(
        "ix_execution_cost_entries_activity_id",
        "execution_cost_entries",
        ["activity_id"],
    )
    op.create_index(
        "ix_execution_cost_entries_budget_item_id",
        "execution_cost_entries",
        ["budget_item_id"],
    )
    op.create_index(
        "ix_execution_cost_entries_category", "execution_cost_entries", ["category"]
    )


def downgrade() -> None:
    op.drop_table("execution_cost_entries")
    op.drop_table("daily_activity_entries")
    op.drop_table("daily_reports")
    with op.batch_alter_table("schedule_activities") as batch_op:
        batch_op.drop_index("ix_schedule_activities_work_calendar_id")
        batch_op.drop_constraint(
            "fk_schedule_activities_work_calendar_id_work_calendars",
            type_="foreignkey",
        )
        batch_op.drop_column("work_calendar_id")
