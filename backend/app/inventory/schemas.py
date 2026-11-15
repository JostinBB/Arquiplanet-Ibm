from datetime import date, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    field_serializer,
    field_validator,
    model_validator,
)

from app.costs.money import MAX_SAFE_CENTS
from app.inventory.calculator import movement_total_cents, normalize_quantity


DocumentType = Literal[
    "receipt",
    "transfer",
    "consumption",
    "return",
    "adjustment_in",
    "adjustment_out",
    "reversal",
]


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WarehouseCreate(StrictSchema):
    name: str = Field(min_length=1, max_length=255)
    canton_id: UUID
    parish_id: UUID | None = None
    address: str | None = None
    project_ids: list[UUID] = Field(default_factory=list)
    default_project_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("El nombre de la bodega es obligatorio.")
        return normalized


class WarehouseUpdate(StrictSchema):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    canton_id: UUID | None = None
    parish_id: UUID | None = None
    address: str | None = None
    project_ids: list[UUID] | None = None
    default_project_id: UUID | None = None

    @field_validator("name", "canton_id", "project_ids", mode="before")
    @classmethod
    def required_updates_cannot_be_null(cls, value):
        if value is None:
            raise ValueError("El campo no puede ser nulo.")
        return value

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("El nombre de la bodega es obligatorio.")
        return normalized


class WarehouseRead(StrictSchema):
    id: UUID
    display_number: int
    code: str
    name: str
    canton_id: UUID
    parish_id: UUID | None
    address: str | None
    project_ids: list[UUID]
    default_project_id: UUID | None
    row_version: int
    archived_at: datetime | None
    created_at: datetime
    updated_at: datetime


class InventoryDocumentCreate(StrictSchema):
    document_type: DocumentType
    project_id: UUID | None = None
    occurred_on: date
    reference: str | None = Field(default=None, max_length=255)
    responsible: str = Field(min_length=1, max_length=255)
    reason: str | None = None

    @field_validator("document_type")
    @classmethod
    def reversal_is_service_only(cls, value: str) -> str:
        if value == "reversal":
            raise ValueError("La reversiÃ³n se crea desde un documento publicado.")
        return value

    @field_validator("responsible")
    @classmethod
    def normalize_responsible(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("El responsable es obligatorio.")
        return normalized


class InventoryDocumentUpdate(StrictSchema):
    project_id: UUID | None = None
    occurred_on: date | None = None
    reference: str | None = Field(default=None, max_length=255)
    responsible: str | None = Field(default=None, min_length=1, max_length=255)
    reason: str | None = None

    @field_validator("occurred_on", "responsible", mode="before")
    @classmethod
    def required_updates_cannot_be_null(cls, value):
        if value is None:
            raise ValueError("El campo no puede ser nulo.")
        return value

    @field_validator("responsible")
    @classmethod
    def normalize_responsible(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not normalized:
            raise ValueError("El responsable es obligatorio.")
        return normalized


class InventoryMovementCreate(StrictSchema):
    warehouse_id: UUID
    resource_id: UUID
    budget_item_id: UUID | None = None
    quantity_delta: Decimal = Field(max_digits=18, decimal_places=6)
    unit_cost_cents: StrictInt | None = Field(
        default=None, ge=0, le=MAX_SAFE_CENTS
    )
    notes: str | None = None
    sort_order: StrictInt = Field(default=0, ge=0)

    @field_validator("quantity_delta", mode="before")
    @classmethod
    def quantity_must_be_decimal_string(cls, value):
        if not isinstance(value, str):
            raise ValueError("La cantidad debe enviarse como texto decimal.")
        try:
            return normalize_quantity(Decimal(value))
        except (ValueError, ArithmeticError) as exc:
            raise ValueError(
                "La cantidad debe ser distinta de cero y tener mÃ¡ximo seis decimales."
            ) from exc

    @model_validator(mode="after")
    def total_cost_must_be_safe(self):
        if self.unit_cost_cents is not None:
            movement_total_cents(self.unit_cost_cents, self.quantity_delta)
        return self


class InventoryDocumentWithMovementsCreate(StrictSchema):
    document: InventoryDocumentCreate
    movements: list[InventoryMovementCreate] = Field(min_length=1)


class InventoryMovementRead(StrictSchema):
    id: UUID
    document_id: UUID
    warehouse_id: UUID
    resource_id: UUID
    budget_item_id: UUID | None
    quantity_delta: Decimal
    unit_cost_cents: int | None
    total_cost_cents: int | None
    notes: str | None
    sort_order: int
    created_at: datetime

    @field_serializer("quantity_delta")
    def serialize_quantity(self, value: Decimal) -> str:
        return format(value, ".6f")


class InventoryDocumentRead(StrictSchema):
    id: UUID
    display_number: int
    document_type: str
    status: str
    project_id: UUID | None
    occurred_on: date
    reference: str | None
    responsible: str
    reason: str | None
    reverses_document_id: UUID | None
    posted_at: datetime | None
    row_version: int
    created_at: datetime
    updated_at: datetime
    movements: list[InventoryMovementRead]


class InventoryReverse(StrictSchema):
    reason: str = Field(min_length=1)


class InventoryBalanceRead(StrictSchema):
    warehouse_id: UUID
    warehouse_name: str
    resource_id: UUID
    resource_name: str
    unit_symbol: str
    inventory_policy: str
    project_ids: list[UUID]
    quantity: Decimal

    @field_serializer("quantity")
    def serialize_quantity(self, value: Decimal) -> str:
        return format(value, ".6f")
