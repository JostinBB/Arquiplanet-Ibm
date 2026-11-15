from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CountryRead(OrmSchema):
    id: UUID
    iso_code: str
    official_code: str | None
    name: str
    is_active: bool


class ProvinceRead(OrmSchema):
    id: UUID
    country_id: UUID
    official_code: str | None
    name: str
    is_active: bool


class CantonRead(OrmSchema):
    id: UUID
    province_id: UUID
    official_code: str | None
    name: str
    is_active: bool


class ParishRead(OrmSchema):
    id: UUID
    canton_id: UUID
    official_code: str | None
    name: str
    parish_type: str
    is_active: bool


class LocationSearchRead(BaseModel):
    id: UUID
    official_code: str
    name: str
    parish_type: str
    canton_id: UUID
    canton: str
    province: str
    country: str
    label: str
    is_active: bool

    @classmethod
    def from_parish(cls, parish) -> "LocationSearchRead":
        canton = parish.canton
        province = canton.province
        country = province.country
        return cls(
            id=parish.id,
            official_code=parish.official_code,
            name=parish.name,
            parish_type=parish.parish_type,
            canton_id=canton.id,
            canton=canton.name,
            province=province.name,
            country=country.name,
            label=f"{parish.name} — {canton.name} — {province.name} — {country.name}",
            is_active=parish.is_active,
        )


class LocationCatalogReleaseRead(OrmSchema):
    id: UUID
    source_name: str
    version: str
    effective_date: date
    source_url: str
    checksum: str
    imported_at: datetime
