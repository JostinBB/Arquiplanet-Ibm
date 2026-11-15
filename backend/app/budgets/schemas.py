from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.catalogs import WORK_CLASSIFICATIONS
from app.costs.money import MAX_SAFE_CENTS


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class BudgetCreate(BaseModel):
    project_id: UUID
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    base_date: date

    @model_validator(mode="after")
    def normalize(self):
        self.code = self.code.strip().upper() if self.code else None
        return self


class BudgetMutation(BaseModel):
    row_version: int = Field(ge=1)


class BudgetPublish(BudgetMutation):
    reason: str | None = None


class BudgetDuplicate(BaseModel):
    reason: str | None = None


class SectionCreate(BudgetMutation):
    model_config = ConfigDict(extra="forbid")

    classification: str = Field(min_length=1, max_length=50)
    parent_id: UUID | None = None

    @field_validator("classification")
    @classmethod
    def official_classification(cls, value: str) -> str:
        normalized = value.strip().casefold()
        if normalized not in WORK_CLASSIFICATIONS:
            raise ValueError("La clasificaci\u00f3n no pertenece al cat\u00e1logo oficial.")
        return normalized

class ItemCreate(BudgetMutation):
    code: str = Field(min_length=1, max_length=50)
    description: str = Field(min_length=1)
    quantity: Decimal = Field(gt=0, max_digits=18, decimal_places=6)
    apu_version_id: UUID
    sort_order: int = Field(default=0, ge=0)


class AdjustmentCreate(BudgetMutation):
    name: str = Field(min_length=1, max_length=120)
    cost_type: Literal["indirect", "tax"] = "indirect"
    kind: Literal["percentage", "fixed"]
    sort_order: int = Field(default=0, ge=0)
    rate: Decimal | None = Field(default=None, ge=0, max_digits=18, decimal_places=6)
    fixed_cents: int | None = Field(default=None, ge=0, le=MAX_SAFE_CENTS)
    base: Literal["direct", "running_total"] = "direct"

    @model_validator(mode="after")
    def validate_amount(self):
        if self.kind == "percentage" and self.rate is None:
            raise ValueError("La tasa es obligatoria para un ajuste porcentual.")
        if self.kind == "fixed" and self.fixed_cents is None:
            raise ValueError("El valor fijo es obligatorio para un ajuste fijo.")
        return self


class BudgetItemRead(OrmSchema):
    id: UUID
    section_id: UUID
    code: str
    description: str
    quantity: Decimal
    unit_id: UUID
    apu_version_id: UUID
    unit_price_cents: int
    subtotal_cents: int
    sort_order: int


class BudgetSectionRead(OrmSchema):
    id: UUID
    budget_id: UUID
    parent_id: UUID | None
    code: str
    name: str
    classification: str | None
    sort_order: int
    items: list[BudgetItemRead]


class BudgetAdjustmentRead(OrmSchema):
    id: UUID
    budget_id: UUID
    name: str
    cost_type: str
    kind: str
    sort_order: int
    rate: Decimal | None
    fixed_cents: int | None
    base: str
    amount_cents: int


class BudgetRead(OrmSchema):
    id: UUID
    display_number: int
    project_id: UUID
    code: str
    name: str
    revision_number: int
    previous_budget_id: UUID | None
    base_date: date
    status: str
    direct_total_cents: int
    adjustment_total_cents: int
    total_cents: int
    published_at: datetime | None
    row_version: int
    archived_at: datetime | None
    sections: list[BudgetSectionRead]
    adjustments: list[BudgetAdjustmentRead]


class SectionTotal(BaseModel):
    section_id: UUID
    code: str
    name: str
    total_cents: int


class CostTypeTotal(BaseModel):
    cost_type: Literal["direct", "indirect", "tax"]
    total_cents: int


class ResourceCategoryTotal(BaseModel):
    category: str
    total_cents: int


class BudgetSummary(BaseModel):
    budget_id: UUID
    currency: str
    direct_total_cents: int
    adjustment_total_cents: int
    total_cents: int
    cost_type_totals: list[CostTypeTotal]
    resource_category_totals: list[ResourceCategoryTotal]
    section_totals: list[SectionTotal]
