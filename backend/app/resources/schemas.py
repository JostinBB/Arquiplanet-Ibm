from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.costs.money import MAX_SAFE_CENTS


RESOURCE_CATEGORIES = Literal["material", "labor", "equipment", "transport", "auxiliary"]
INVENTORY_POLICIES = Literal["stockable", "returnable", "non_stock"]


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ResourceCreate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    category: RESOURCE_CATEGORIES
    inventory_policy: INVENTORY_POLICIES | None = None
    unit_id: UUID
    description: str | None = None
    classification_code: str | None = None

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else value


class ResourceUpdate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    category: RESOURCE_CATEGORIES | None = None
    inventory_policy: INVENTORY_POLICIES | None = None
    unit_id: UUID | None = None
    description: str | None = None
    classification_code: str | None = None

    @field_validator("inventory_policy", mode="before")
    @classmethod
    def inventory_policy_cannot_be_null(cls, value):
        if value is None:
            raise ValueError("La polÃ­tica de inventario no puede ser nula.")
        return value

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else value


class ResourceRead(OrmSchema):
    id: UUID
    display_number: int
    code: str
    name: str
    category: str
    inventory_policy: str
    unit_id: UUID
    description: str | None
    classification_code: str | None
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class ResourcePriceCreate(BaseModel):
    amount_cents: int = Field(ge=0, le=MAX_SAFE_CENTS)
    source: str = Field(min_length=1, max_length=255)
    supplier: str | None = None
    country_id: UUID | None = None
    province_id: UUID | None = None
    canton_id: UUID | None = None
    parish_id: UUID | None = None
    captured_at: date
    valid_from: date
    valid_to: date | None = None
    tax_included: bool = False
    tax_rate: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)
    notes: str | None = None

    @model_validator(mode="after")
    def validate_dates(self):
        if self.valid_to and self.valid_to < self.valid_from:
            raise ValueError("La fecha final no puede ser anterior a la fecha inicial.")
        return self

    @model_validator(mode="after")
    def validate_location_level(self):
        if sum(value is not None for value in (
            self.country_id, self.province_id, self.canton_id, self.parish_id
        )) != 1:
            raise ValueError("Selecciona una sola ubicación para el precio.")
        return self


class ResourcePriceRead(OrmSchema):
    id: UUID
    resource_id: UUID
    amount_cents: int
    source: str
    supplier: str | None
    country: str
    province: str | None
    canton: str | None
    parish: str | None
    country_id: UUID | None
    province_id: UUID | None
    canton_id: UUID | None
    parish_id: UUID | None
    captured_at: date
    valid_from: date
    valid_to: date | None
    tax_included: bool
    tax_rate: Decimal | None
    notes: str | None
    created_at: datetime
