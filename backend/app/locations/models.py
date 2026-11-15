from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TimestampMixin


def _default_search_name(context) -> str:
    return str(context.get_current_parameters()["name"]).casefold()


class LocationCatalogRelease(Base):
    __tablename__ = "location_catalog_releases"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    source_name: Mapped[str] = mapped_column(String(160))
    version: Mapped[str] = mapped_column(String(40), unique=True)
    effective_date: Mapped[date] = mapped_column(Date)
    source_url: Mapped[str] = mapped_column(Text)
    checksum: Mapped[str] = mapped_column(String(64), unique=True)
    imported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Country(Base, TimestampMixin):
    __tablename__ = "countries"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    iso_code: Mapped[str] = mapped_column(String(2), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    official_code: Mapped[str | None] = mapped_column(String(12), unique=True)
    source_release_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("location_catalog_releases.id", ondelete="RESTRICT"),
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    search_name: Mapped[str] = mapped_column(
        String(160), default=_default_search_name, index=True
    )


class Province(Base, TimestampMixin):
    __tablename__ = "provinces"
    __table_args__ = (UniqueConstraint("country_id", "name", name="uq_province_country_name"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    country_id: Mapped[UUID] = mapped_column(ForeignKey("countries.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    official_code: Mapped[str | None] = mapped_column(String(12), unique=True)
    source_release_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("location_catalog_releases.id", ondelete="RESTRICT"),
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    search_name: Mapped[str] = mapped_column(
        String(160), default=_default_search_name, index=True
    )
    country: Mapped[Country] = relationship(lazy="joined")


class Canton(Base, TimestampMixin):
    __tablename__ = "cantons"
    __table_args__ = (UniqueConstraint("province_id", "name", name="uq_canton_province_name"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    province_id: Mapped[UUID] = mapped_column(ForeignKey("provinces.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    official_code: Mapped[str | None] = mapped_column(String(12), unique=True)
    source_release_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("location_catalog_releases.id", ondelete="RESTRICT"),
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    search_name: Mapped[str] = mapped_column(
        String(160), default=_default_search_name, index=True
    )
    province: Mapped[Province] = relationship(lazy="joined")


class Parish(Base, TimestampMixin):
    __tablename__ = "parishes"
    __table_args__ = (
        UniqueConstraint(
            "canton_id",
            "name",
            "official_code",
            name="uq_parish_canton_name_official_code",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    canton_id: Mapped[UUID] = mapped_column(ForeignKey("cantons.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(120), index=True)
    official_code: Mapped[str | None] = mapped_column(String(12), unique=True)
    source_release_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("location_catalog_releases.id", ondelete="RESTRICT"),
        index=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    search_name: Mapped[str] = mapped_column(
        String(160), default=_default_search_name, index=True
    )
    parish_type: Mapped[str] = mapped_column(String(20), default="unspecified")
    canton: Mapped[Canton] = relationship(lazy="joined")
