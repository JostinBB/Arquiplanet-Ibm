from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import ArchiveMixin, Base, TimestampMixin, VersionMixin


class Budget(Base, TimestampMixin, ArchiveMixin, VersionMixin):
    __tablename__ = "budgets"
    __table_args__ = (
        UniqueConstraint("project_id", "code", "revision_number", name="uq_budget_revision"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, default=0, index=True)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(50), index=True)
    name: Mapped[str] = mapped_column(String(255))
    revision_number: Mapped[int] = mapped_column(default=1)
    previous_budget_id: Mapped[UUID | None] = mapped_column(ForeignKey("budgets.id", ondelete="SET NULL"))
    base_date: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    direct_total_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    adjustment_total_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    total_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sections: Mapped[list["BudgetSection"]] = relationship(
        back_populates="budget",
        order_by="BudgetSection.sort_order",
        passive_deletes=True,
    )
    adjustments: Mapped[list["BudgetAdjustment"]] = relationship(
        back_populates="budget",
        order_by="BudgetAdjustment.sort_order",
        passive_deletes=True,
    )


class BudgetSection(Base, TimestampMixin):
    __tablename__ = "budget_sections"
    __table_args__ = (
        UniqueConstraint("budget_id", "code", name="uq_budget_section_code"),
        CheckConstraint(
            "classification IS NULL OR classification IN "
            "('preliminares', 'drenes_subdrenes', 'hidrosanitarias', 'cimentacion', "
            "'estructura_metalica', 'mamposteria', 'acabados', 'electrico', 'exteriores')",
            name="ck_budget_sections_classification",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    budget_id: Mapped[UUID] = mapped_column(ForeignKey("budgets.id", ondelete="CASCADE"), index=True)
    parent_id: Mapped[UUID | None] = mapped_column(ForeignKey("budget_sections.id", ondelete="CASCADE"))
    code: Mapped[str] = mapped_column(String(50))
    name: Mapped[str] = mapped_column(String(255))
    # Nullable only for sections imported before the official catalog existed.
    # New API-created sections always set an official key in the service layer.
    classification: Mapped[str | None] = mapped_column(String(50), nullable=True)
    work_classification_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("work_classifications.id", ondelete="RESTRICT"), index=True
    )
    sort_order: Mapped[int] = mapped_column(default=0)
    budget: Mapped[Budget] = relationship(back_populates="sections")
    items: Mapped[list["BudgetItem"]] = relationship(
        back_populates="section",
        order_by="BudgetItem.sort_order",
        passive_deletes=True,
    )


class BudgetItem(Base, TimestampMixin):
    __tablename__ = "budget_items"
    __table_args__ = (UniqueConstraint("section_id", "code", name="uq_budget_item_code"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    section_id: Mapped[UUID] = mapped_column(ForeignKey("budget_sections.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(50))
    description: Mapped[str] = mapped_column(Text)
    quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id", ondelete="RESTRICT"))
    apu_version_id: Mapped[UUID] = mapped_column(ForeignKey("apu_versions.id", ondelete="RESTRICT"), index=True)
    unit_price_cents: Mapped[int] = mapped_column(BigInteger)
    subtotal_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    sort_order: Mapped[int] = mapped_column(default=0)
    section: Mapped[BudgetSection] = relationship(back_populates="items")


class BudgetAdjustment(Base, TimestampMixin):
    __tablename__ = "budget_adjustments"
    __table_args__ = (
        CheckConstraint("cost_type IN ('indirect', 'tax')", name="ck_budget_adjustments_cost_type"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    budget_id: Mapped[UUID] = mapped_column(ForeignKey("budgets.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    cost_type: Mapped[str] = mapped_column(String(30), default="indirect")
    kind: Mapped[str] = mapped_column(String(30), default="percentage")
    sort_order: Mapped[int] = mapped_column(default=0)
    rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    fixed_cents: Mapped[int | None] = mapped_column(BigInteger)
    base: Mapped[str] = mapped_column(String(40), default="direct")
    amount_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    budget: Mapped[Budget] = relationship(back_populates="adjustments")
