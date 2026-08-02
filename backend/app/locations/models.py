from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TimestampMixin


class Country(Base, TimestampMixin):
    __tablename__ = "countries"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    iso_code: Mapped[str] = mapped_column(String(2), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)


class Province(Base, TimestampMixin):
    __tablename__ = "provinces"
    __table_args__ = (UniqueConstraint("country_id", "name", name="uq_province_country_name"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    country_id: Mapped[UUID] = mapped_column(ForeignKey("countries.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    country: Mapped[Country] = relationship(lazy="joined")


class Canton(Base, TimestampMixin):
    __tablename__ = "cantons"
    __table_args__ = (UniqueConstraint("province_id", "name", name="uq_canton_province_name"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    province_id: Mapped[UUID] = mapped_column(ForeignKey("provinces.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    province: Mapped[Province] = relationship(lazy="joined")


class Parish(Base, TimestampMixin):
    __tablename__ = "parishes"
    __table_args__ = (UniqueConstraint("canton_id", "name", name="uq_parish_canton_name"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    canton_id: Mapped[UUID] = mapped_column(ForeignKey("cantons.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    canton: Mapped[Canton] = relationship(lazy="joined")
