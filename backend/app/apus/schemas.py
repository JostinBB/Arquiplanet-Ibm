from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.catalogs import WORK_CLASSIFICATIONS
from app.costs.money import MAX_SAFE_CENTS


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ApuCreate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    output_unit_id: UUID
    base_date: date
    scope: str = "general"
    project_id: UUID | None = None
    classification: str = Field(min_length=1, max_length=50)

    @field_validator("code")
    @classmethod
    def uppercase_code(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("El código no puede estar vacío.")
        return normalized

    @field_validator("classification")
    @classmethod
    def official_classification(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if normalized not in WORK_CLASSIFICATIONS:
            raise ValueError("La clasificaci\u00f3n no pertenece al cat\u00e1logo oficial.")
        return normalized

    @model_validator(mode="after")
    def validate_scope(self):
        if self.scope not in {"general", "project"}:
            raise ValueError("El alcance debe ser general o project.")
        if self.scope == "general" and self.project_id is not None:
            raise ValueError("Un APU general no puede pertenecer a un proyecto.")
        if self.scope == "project" and self.project_id is None:
            raise ValueError("Un APU de proyecto requiere project_id.")
        return self


class ApuComponentCreate(BaseModel):
    resource_id: UUID
    resource_price_id: UUID
    input_quantity: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    consumption_coefficient: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    waste_rate: Decimal = Field(default=Decimal("0"), ge=0, max_digits=18, decimal_places=6)
    performance: Decimal | None = Field(default=None, gt=0, max_digits=18, decimal_places=6)
    sort_order: int = Field(default=0, ge=0)
    row_version: int = Field(ge=1)

    @model_validator(mode="after")
    def require_quantity_or_legacy_coefficient(self):
        if self.input_quantity is None and self.consumption_coefficient is None:
            raise ValueError("Ingresa una cantidad o coeficiente de consumo.")
        if self.input_quantity is not None and self.consumption_coefficient is not None:
            raise ValueError("Ingresa cantidad o coeficiente de consumo, no ambos.")
        return self


class ApuComponentRead(OrmSchema):
    id: UUID
    resource_id: UUID
    resource_price_id: UUID
    input_quantity: Decimal
    consumption_coefficient: Decimal
    waste_rate: Decimal
    performance: Decimal | None
    sort_order: int
    unit_price_cents: int
    subtotal_cents: int


class ApuVersionRead(OrmSchema):
    id: UUID
    apu_id: UUID
    version_number: int
    status: str
    base_date: date
    direct_cost_cents: int
    category_subtotals_cents: dict[str, int]
    indirect_rate: Decimal
    indirect_cost_cents: int
    other_indirect_cents: int
    unit_price_cents: int
    notes: str | None
    change_reason: str | None
    published_at: datetime | None
    row_version: int
    components: list[ApuComponentRead]


class ApuRead(OrmSchema):
    id: UUID
    display_number: int
    code: str
    name: str
    description: str | None
    output_unit_id: UUID
    scope: str
    project_id: UUID | None
    source_apu_id: UUID | None
    classification: str | None
    status: str
    archived_at: datetime | None


class ApuDetail(ApuRead):
    versions: list[ApuVersionRead]


class VersionMutation(BaseModel):
    row_version: int = Field(ge=1)


class VersionUpdate(VersionMutation):
    notes: str | None = None
    indirect_rate: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)
    other_indirect_cents: int | None = Field(default=None, ge=0, le=MAX_SAFE_CENTS)


class PublishRequest(VersionMutation):
    reason: str | None = None


class DuplicateRequest(BaseModel):
    reason: str | None = None


class ApuCopyRequest(BaseModel):
    source_apu_ids: list[UUID] = Field(min_length=1)
    target_project_id: UUID

    @field_validator("source_apu_ids")
    @classmethod
    def unique_sources(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Cada APU de origen debe seleccionarse una sola vez.")
        return value


class ApuExportRequest(BaseModel):
    apu_ids: list[UUID] = Field(min_length=1)

    @field_validator("apu_ids")
    @classmethod
    def unique_apu_ids(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Cada APU se puede seleccionar una sola vez.")
        return value
