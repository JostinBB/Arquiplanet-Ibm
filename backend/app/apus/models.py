from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import ArchiveMixin, Base, TimestampMixin, VersionMixin
from app.costs.calculator import percentage_total


class Apu(Base, TimestampMixin, ArchiveMixin):
    __tablename__ = "apus"
    __table_args__ = (
        CheckConstraint(
            "classification IS NULL OR classification IN "
            "('preliminares', 'drenes_subdrenes', 'hidrosanitarias', 'cimentacion', "
            "'estructura_metalica', 'mamposteria', 'acabados', 'electrico', 'exteriores')",
            name="ck_apus_classification",
        ),
        CheckConstraint(
            "(scope = 'general' AND project_id IS NULL) OR "
            "(scope = 'project' AND project_id IS NOT NULL)",
            name="ck_apus_scope_project",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, default=0, index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    output_unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id", ondelete="RESTRICT"))
    scope: Mapped[str] = mapped_column(String(30), default="general")
    project_id: Mapped[UUID | None] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    source_apu_id: Mapped[UUID | None] = mapped_column(ForeignKey("apus.id", ondelete="SET NULL"), index=True)
    classification: Mapped[str | None] = mapped_column(String(50))
    work_classification_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("work_classifications.id", ondelete="RESTRICT"), index=True
    )
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    versions: Mapped[list["ApuVersion"]] = relationship(
        back_populates="apu",
        order_by="ApuVersion.version_number",
        passive_deletes=True,
    )


class ApuVersion(Base, TimestampMixin, VersionMixin):
    __tablename__ = "apu_versions"
    __table_args__ = (UniqueConstraint("apu_id", "version_number", name="uq_apu_version_number"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    apu_id: Mapped[UUID] = mapped_column(ForeignKey("apus.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int]
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
    base_date: Mapped[date] = mapped_column(Date)
    direct_cost_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    indirect_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0"))
    other_indirect_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    unit_price_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    notes: Mapped[str | None] = mapped_column(Text)
    change_reason: Mapped[str | None] = mapped_column(Text)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    apu: Mapped[Apu] = relationship(back_populates="versions")
    components: Mapped[list["ApuComponent"]] = relationship(
        back_populates="version",
        order_by="ApuComponent.sort_order",
        passive_deletes=True,
    )

    @property
    def indirect_cost_cents(self) -> int:
        return percentage_total(self.direct_cost_cents, self.indirect_rate)

    @property
    def category_subtotals_cents(self) -> dict[str, int]:
        totals: dict[str, int] = {}
        for component in self.components:
            category = component.resource.category
            totals[category] = totals.get(category, 0) + component.subtotal_cents
        return totals


class ApuComponent(Base, TimestampMixin):
    __tablename__ = "apu_components"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    apu_version_id: Mapped[UUID] = mapped_column(ForeignKey("apu_versions.id", ondelete="CASCADE"), index=True)
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("resources.id", ondelete="RESTRICT"), index=True)
    resource_price_id: Mapped[UUID] = mapped_column(ForeignKey("resource_prices.id", ondelete="RESTRICT"))
    input_quantity: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    consumption_coefficient: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    waste_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0"))
    performance: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    sort_order: Mapped[int] = mapped_column(default=0)
    unit_price_cents: Mapped[int] = mapped_column(BigInteger)
    subtotal_cents: Mapped[int] = mapped_column(BigInteger, default=0)
    version: Mapped[ApuVersion] = relationship(back_populates="components")
    resource: Mapped["Resource"] = relationship()
