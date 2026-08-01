from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import ArchiveMixin, Base, TimestampMixin


class Unit(Base, TimestampMixin, ArchiveMixin):
    __tablename__ = "units"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(30), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    symbol: Mapped[str] = mapped_column(String(30))
    dimension: Mapped[str] = mapped_column(String(40))
    display_precision: Mapped[int] = mapped_column(default=3)


class Project(Base, TimestampMixin, ArchiveMixin):
    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("default_indirect_rate >= 0", name="ck_projects_indirect_nonnegative"),
        CheckConstraint("default_tax_rate >= 0", name="ck_projects_tax_nonnegative"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str] = mapped_column(String(80), default="Ecuador")
    province: Mapped[str] = mapped_column(String(120), default="Azuay")
    canton: Mapped[str] = mapped_column(String(120), default="Cuenca")
    parish: Mapped[str | None] = mapped_column(String(120))
    address: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    base_date: Mapped[date] = mapped_column(Date)
    default_indirect_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0"))
    default_tax_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0.13"))
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)
