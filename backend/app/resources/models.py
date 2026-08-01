from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, Boolean, CheckConstraint, Date, ForeignKey, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import ArchiveMixin, Base, TimestampMixin


class Resource(Base, TimestampMixin, ArchiveMixin):
    __tablename__ = "resources"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    category: Mapped[str] = mapped_column(String(40), index=True)
    unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id"))
    description: Mapped[str | None] = mapped_column(Text)
    classification_code: Mapped[str | None] = mapped_column(String(120))
    prices: Mapped[list["ResourcePrice"]] = relationship(back_populates="resource")


class ResourcePrice(Base, TimestampMixin):
    __tablename__ = "resource_prices"
    __table_args__ = (
        CheckConstraint("amount_cents >= 0", name="ck_resource_prices_amount_nonnegative"),
        CheckConstraint("valid_to IS NULL OR valid_to >= valid_from", name="ck_resource_prices_dates"),
        CheckConstraint("tax_rate IS NULL OR tax_rate >= 0", name="ck_resource_prices_tax_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    resource_id: Mapped[UUID] = mapped_column(ForeignKey("resources.id"), index=True)
    amount_cents: Mapped[int] = mapped_column(BigInteger)
    source: Mapped[str] = mapped_column(String(255))
    supplier: Mapped[str | None] = mapped_column(String(255))
    country: Mapped[str] = mapped_column(String(80), default="Ecuador")
    province: Mapped[str | None] = mapped_column(String(120))
    canton: Mapped[str | None] = mapped_column(String(120))
    parish: Mapped[str | None] = mapped_column(String(120))
    captured_at: Mapped[date] = mapped_column(Date)
    valid_from: Mapped[date] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    tax_included: Mapped[bool] = mapped_column(Boolean, default=False)
    tax_rate: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    notes: Mapped[str | None] = mapped_column(Text)
    resource: Mapped[Resource] = relationship(back_populates="prices")
