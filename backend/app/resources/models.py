from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import ArchiveMixin, Base, TimestampMixin


DEFAULT_INVENTORY_POLICIES = {
    "material": "stockable",
    "labor": "non_stock",
    "equipment": "non_stock",
    "transport": "non_stock",
    "auxiliary": "stockable",
}


def _default_inventory_policy(context) -> str:
    category = context.get_current_parameters().get("category")
    return DEFAULT_INVENTORY_POLICIES.get(category, "non_stock")


class Resource(Base, TimestampMixin, ArchiveMixin):
    __tablename__ = "resources"
    __table_args__ = (
        CheckConstraint(
            "inventory_policy IN ('stockable', 'returnable', 'non_stock')",
            name="ck_resources_inventory_policy",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, default=0, index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    inventory_policy: Mapped[str] = mapped_column(String(20), default=_default_inventory_policy)
    unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id", ondelete="RESTRICT"))
    description: Mapped[str | None] = mapped_column(Text)
    classification_code: Mapped[str | None] = mapped_column(String(120))
    prices: Mapped[list["ResourcePrice"]] = relationship(back_populates="resource", passive_deletes=True)


class ResourcePrice(Base, TimestampMixin):
    __tablename__ = "resource_prices"
    __table_args__ = (
        CheckConstraint("amount_cents >= 0", name="ck_resource_prices_amount_nonnegative"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="ck_resource_prices_dates"),
        CheckConstraint("tax_rate IS NULL OR tax_rate >= 0", name="ck_resource_prices_tax_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("resources.id", ondelete="CASCADE"), index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(255))
    supplier: Mapped[str | None] = mapped_column(String(255))
    country_id: Mapped[UUID | None] = mapped_column(ForeignKey("countries.id", ondelete="RESTRICT"), index=True)
    province_id: Mapped[UUID | None] = mapped_column(ForeignKey("provinces.id", ondelete="RESTRICT"), index=True)
    canton_id: Mapped[UUID | None] = mapped_column(ForeignKey("cantons.id", ondelete="RESTRICT"), index=True)
    parish_id: Mapped[UUID | None] = mapped_column(ForeignKey("parishes.id", ondelete="RESTRICT"), index=True)
    country_ref: Mapped["Country | None"] = relationship(foreign_keys=[country_id], lazy="joined")
    province_ref: Mapped["Province | None"] = relationship(foreign_keys=[province_id], lazy="joined")
    canton_ref: Mapped["Canton | None"] = relationship(foreign_keys=[canton_id], lazy="joined")
    parish_ref: Mapped["Parish | None"] = relationship(foreign_keys=[parish_id], lazy="joined")
    captured_at: Mapped[date] = mapped_column(Date)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    tax_included: Mapped[bool] = mapped_column(Boolean, default=False)
    tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    notes: Mapped[str | None] = mapped_column(Text)
    resource: Mapped[Resource] = relationship(back_populates="prices")

    @property
    def country(self) -> str:
        if self.country_ref:
            return self.country_ref.name
        if self.province_ref:
            return self.province_ref.country.name
        if self.canton_ref:
            return self.canton_ref.province.country.name
        if self.parish_ref:
            return self.parish_ref.canton.province.country.name
        return "Ecuador"

    @property
    def province(self) -> str | None:
        if self.province_ref:
            return self.province_ref.name
        if self.canton_ref:
            return self.canton_ref.province.name
        if self.parish_ref:
            return self.parish_ref.canton.province.name
        return None

    @property
    def canton(self) -> str | None:
        if self.canton_ref:
            return self.canton_ref.name
        if self.parish_ref:
            return self.parish_ref.canton.name
        return None

    @property
    def parish(self) -> str | None:
        return self.parish_ref.name if self.parish_ref else None


from app.locations.models import Canton, Country, Parish, Province  # noqa: E402
