from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectCreate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    canton_id: UUID
    parish_id: UUID | None = None
    address: str | None = None
    currency: str = Field(default="USD", min_length=3, max_length=3)
    base_date: date
    default_indirect_rate: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=6)
    default_tax_rate: Decimal = Field(default=Decimal("0.13"), ge=0, max_digits=18, decimal_places=6)

    @field_validator("currency")
    @classmethod
    def uppercase_codes(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("code")
    @classmethod
    def uppercase_optional_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else None


class ProjectUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    canton_id: UUID | None = None
    parish_id: UUID | None = None
    address: str | None = None
    base_date: date | None = None
    default_indirect_rate: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)
    default_tax_rate: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else value


class ProjectRead(OrmSchema):
    id: UUID
    display_number: int
    code: str
    name: str
    description: str | None
    country: str
    province: str
    canton: str
    parish: str | None
    canton_id: UUID
    parish_id: UUID | None
    address: str | None
    currency: str
    base_date: date
    default_indirect_rate: Decimal
    default_tax_rate: Decimal
    status: str
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class UnitCreate(BaseModel):
    code: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=120)
    symbol: str = Field(min_length=1, max_length=30)
    dimension: str = Field(min_length=1, max_length=40)
    display_precision: int = Field(default=3, ge=0, le=6)

    @field_validator("code")
    @classmethod
    def normalize_code(cls, value: str) -> str:
        return value.strip().lower()


class UnitRead(OrmSchema):
    id: UUID
    code: str
    name: str
    symbol: str
    dimension: str
    display_precision: int
    archived_at: datetime | None
