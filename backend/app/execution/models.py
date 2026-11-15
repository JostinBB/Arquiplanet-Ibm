from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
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

from app.core.models import Base, TimestampMixin, VersionMixin


TECHNICAL_QUANTITY = Numeric(18, 6)


class DailyReport(Base, TimestampMixin, VersionMixin):
    __tablename__ = "daily_reports"
    __table_args__ = (
        CheckConstraint(
            "weather IN ('despejado', 'nublado', 'lluvia', 'tormenta', 'otro')",
            name="ck_daily_reports_weather",
        ),
        CheckConstraint(
            "status IN ('draft', 'published', 'corrected')",
            name="ck_daily_reports_status",
        ),
        CheckConstraint("working_hours > 0", name="ck_daily_reports_working_hours_positive"),
        UniqueConstraint("corrects_report_id", name="uq_daily_reports_corrects_once"),
        Index(
            "uq_daily_reports_effective_schedule_date",
            "schedule_id",
            "report_date",
            unique=True,
            postgresql_where=text("status = 'published'"),
            sqlite_where=text("status = 'published'"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT"), index=True
    )
    schedule_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedules.id", ondelete="RESTRICT"), index=True
    )
    report_date: Mapped[date] = mapped_column(Date, index=True)
    responsible: Mapped[str] = mapped_column(String(255))
    weather: Mapped[str] = mapped_column(String(20))
    working_hours: Mapped[Decimal] = mapped_column(TECHNICAL_QUANTITY)
    general_notes: Mapped[str | None] = mapped_column(Text)
    non_working_reason: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    corrects_report_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("daily_reports.id", ondelete="RESTRICT")
    )
    correction_reason: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    activities: Mapped[list["DailyActivityEntry"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="DailyActivityEntry.created_at",
    )
    costs: Mapped[list["ExecutionCostEntry"]] = relationship(
        back_populates="report",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ExecutionCostEntry.created_at",
    )


class DailyActivityEntry(Base, TimestampMixin):
    __tablename__ = "daily_activity_entries"
    __table_args__ = (
        UniqueConstraint(
            "daily_report_id", "activity_id", name="uq_daily_activity_report_activity"
        ),
        CheckConstraint(
            "entry_status IN ('worked', 'started', 'completed', 'suspended', 'not_worked')",
            name="ck_daily_activity_entries_status",
        ),
        CheckConstraint("quantity_today >= 0", name="ck_daily_activity_quantity_nonnegative"),
        CheckConstraint("work_hours >= 0", name="ck_daily_activity_hours_nonnegative"),
        CheckConstraint("crew_size >= 0", name="ck_daily_activity_crew_nonnegative"),
        CheckConstraint(
            "remaining_duration_days IS NULL OR remaining_duration_days >= 0",
            name="ck_daily_activity_remaining_nonnegative",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    daily_report_id: Mapped[UUID] = mapped_column(
        ForeignKey("daily_reports.id", ondelete="CASCADE"), index=True
    )
    activity_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="RESTRICT"), index=True
    )
    entry_status: Mapped[str] = mapped_column(String(20))
    quantity_today: Mapped[Decimal] = mapped_column(
        TECHNICAL_QUANTITY, default=Decimal("0.000000")
    )
    work_hours: Mapped[Decimal] = mapped_column(
        TECHNICAL_QUANTITY, default=Decimal("0.000000")
    )
    crew_size: Mapped[int] = mapped_column(Integer, default=0)
    remaining_duration_days: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)

    report: Mapped[DailyReport] = relationship(back_populates="activities")


class ExecutionCostEntry(Base, TimestampMixin):
    __tablename__ = "execution_cost_entries"
    __table_args__ = (
        CheckConstraint(
            "category IN ('labor', 'equipment', 'transport', 'subcontract', 'extra')",
            name="ck_execution_cost_entries_category",
        ),
        CheckConstraint("quantity > 0", name="ck_execution_cost_quantity_positive"),
        CheckConstraint("unit_cost_cents >= 0", name="ck_execution_cost_unit_nonnegative"),
        CheckConstraint("total_cents >= 0", name="ck_execution_cost_total_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    daily_report_id: Mapped[UUID] = mapped_column(
        ForeignKey("daily_reports.id", ondelete="CASCADE"), index=True
    )
    activity_id: Mapped[UUID] = mapped_column(
        ForeignKey("schedule_activities.id", ondelete="RESTRICT"), index=True
    )
    budget_item_id: Mapped[UUID] = mapped_column(
        ForeignKey("budget_items.id", ondelete="RESTRICT"), index=True
    )
    category: Mapped[str] = mapped_column(String(20), index=True)
    description: Mapped[str] = mapped_column(String(255))
    quantity: Mapped[Decimal] = mapped_column(TECHNICAL_QUANTITY)
    unit_cost_cents: Mapped[int] = mapped_column(BigInteger)
    total_cents: Mapped[int] = mapped_column(BigInteger)
    reference: Mapped[str | None] = mapped_column(String(255))

    report: Mapped[DailyReport] = relationship(back_populates="costs")
