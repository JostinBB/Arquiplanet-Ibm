from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, ForeignKey, Integer, Numeric, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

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
        CheckConstraint("approx_area IS NULL OR approx_area > 0", name="ck_projects_area_positive"),
        CheckConstraint("floor_count IS NULL OR floor_count > 0", name="ck_projects_floor_count_positive"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, default=0, index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    description: Mapped[str | None] = mapped_column(Text)
    client_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("clients.id", ondelete="RESTRICT"),
        index=True,
    )
    responsible_name: Mapped[str | None] = mapped_column(String(255))
    project_type_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("project_types.id", ondelete="RESTRICT"),
        index=True,
    )
    approx_area: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    floor_count: Mapped[int | None] = mapped_column(Integer)
    tentative_start_date: Mapped[date | None] = mapped_column(Date)
    canton_id: Mapped[UUID] = mapped_column(ForeignKey("cantons.id", ondelete="RESTRICT"), index=True)
    parish_id: Mapped[UUID | None] = mapped_column(ForeignKey("parishes.id", ondelete="RESTRICT"), index=True)
    canton_ref: Mapped["Canton"] = relationship(foreign_keys=[canton_id], lazy="joined")
    parish_ref: Mapped["Parish | None"] = relationship(foreign_keys=[parish_id], lazy="joined")
    client_ref: Mapped["Client | None"] = relationship(foreign_keys=[client_id], lazy="joined")
    project_type_ref: Mapped["ProjectType | None"] = relationship(
        foreign_keys=[project_type_id], lazy="joined"
    )
    address: Mapped[str | None] = mapped_column(Text)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    base_date: Mapped[date] = mapped_column(Date)
    default_indirect_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0"))
    default_tax_rate: Mapped[Decimal] = mapped_column(Numeric(18, 6), default=Decimal("0.13"))
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)

    @property
    def country(self) -> str:
        return self.canton_ref.province.country.name

    @property
    def province(self) -> str:
        return self.canton_ref.province.name

    @property
    def canton(self) -> str:
        return self.canton_ref.name

    @property
    def parish(self) -> str | None:
        return self.parish_ref.name if self.parish_ref else None

    @property
    def client(self) -> "Client | None":
        return self.client_ref

    @property
    def project_type(self) -> "ProjectType | None":
        return self.project_type_ref

    @property
    def needs_profile_completion(self) -> bool:
        return any(
            (
                self.client_id is None,
                not self.responsible_name,
                self.project_type_id is None,
                self.parish_id is None,
            )
        )


from app.locations.models import Canton, Parish  # noqa: E402
from app.clients.models import Client  # noqa: E402
from app.templates.models import ProjectType  # noqa: E402
