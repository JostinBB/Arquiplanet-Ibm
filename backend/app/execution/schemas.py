from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_serializer, field_validator, model_validator

from app.costs.money import MAX_SAFE_CENTS


Weather = Literal["despejado", "nublado", "lluvia", "tormenta", "otro"]
EntryStatus = Literal["worked", "started", "completed", "suspended", "not_worked"]
CostCategory = Literal["labor", "equipment", "transport", "subcontract", "extra"]


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


def _decimal_text(value: object, label: str, *, positive: bool = False) -> Decimal:
    if isinstance(value, Decimal):
        parsed = value
    else:
        if not isinstance(value, str):
            raise ValueError(f"{label} debe enviarse como texto decimal.")
        try:
            parsed = Decimal(value)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError(f"{label} debe enviarse como texto decimal.") from exc
    if not parsed.is_finite() or parsed.as_tuple().exponent < -6:
        raise ValueError(f"{label} admite máximo seis decimales.")
    if (positive and parsed <= 0) or (not positive and parsed < 0):
        qualifier = "positiva" if positive else "no negativa"
        raise ValueError(f"{label} debe ser {qualifier}.")
    return parsed.quantize(Decimal("0.000001"))


class DailyActivityEntryCreate(StrictSchema):
    activity_id: UUID
    entry_status: EntryStatus
    quantity_today: Decimal = Decimal("0.000000")
    work_hours: Decimal = Decimal("0.000000")
    crew_size: StrictInt = Field(default=0, ge=0)
    remaining_duration_days: StrictInt | None = Field(default=None, ge=0)
    notes: str | None = None

    @field_validator("quantity_today", "work_hours", mode="before")
    @classmethod
    def decimals_are_text(cls, value, info):
        return _decimal_text(
            value,
            "La cantidad" if info.field_name == "quantity_today" else "Las horas",
        )

    @field_serializer("quantity_today", "work_hours")
    def serialize_decimal(self, value: Decimal) -> str:
        return format(value, ".6f")


class ExecutionCostEntryCreate(StrictSchema):
    activity_id: UUID
    budget_item_id: UUID
    category: CostCategory
    description: str = Field(min_length=1, max_length=255)
    quantity: Decimal
    unit_cost_cents: StrictInt = Field(ge=0, le=MAX_SAFE_CENTS)
    reference: str | None = Field(default=None, max_length=255)

    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str) -> str:
        if not (cleaned := value.strip()):
            raise ValueError("La descripción es obligatoria.")
        return cleaned

    @field_validator("quantity", mode="before")
    @classmethod
    def quantity_is_text(cls, value):
        return _decimal_text(value, "La cantidad", positive=True)

    @field_serializer("quantity")
    def serialize_quantity(self, value: Decimal) -> str:
        return format(value, ".6f")


class DailyReportCreate(StrictSchema):
    project_id: UUID
    schedule_id: UUID
    report_date: date
    responsible: str = Field(min_length=1, max_length=255)
    weather: Weather
    working_hours: Decimal
    general_notes: str | None = None
    non_working_reason: str | None = None
    activities: list[DailyActivityEntryCreate] = Field(default_factory=list)
    costs: list[ExecutionCostEntryCreate] = Field(default_factory=list)

    @field_validator("responsible")
    @classmethod
    def clean_responsible(cls, value: str) -> str:
        if not (cleaned := value.strip()):
            raise ValueError("El responsable es obligatorio.")
        return cleaned

    @field_validator("working_hours", mode="before")
    @classmethod
    def hours_are_text(cls, value):
        return _decimal_text(value, "Las horas de jornada", positive=True)

    @field_serializer("working_hours")
    def serialize_hours(self, value: Decimal) -> str:
        return format(value, ".6f")


class DailyReportUpdate(StrictSchema):
    row_version: StrictInt = Field(ge=1)
    responsible: str | None = Field(default=None, min_length=1, max_length=255)
    weather: Weather | None = None
    working_hours: Decimal | None = None
    general_notes: str | None = None
    non_working_reason: str | None = None
    activities: list[DailyActivityEntryCreate] | None = None
    costs: list[ExecutionCostEntryCreate] | None = None

    @field_validator("working_hours", mode="before")
    @classmethod
    def hours_are_text(cls, value):
        return None if value is None else _decimal_text(value, "Las horas de jornada", positive=True)

    @model_validator(mode="after")
    def collections_cannot_be_explicit_null(self):
        for field in ("activities", "costs"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} debe ser una lista; usa [] para vaciarla.")
        return self


class DailyReportCorrectionCreate(StrictSchema):
    reason: str = Field(min_length=1)


class DailyActivityEntryRead(DailyActivityEntryCreate):
    id: UUID
    daily_report_id: UUID
    created_at: datetime


class ExecutionCostEntryRead(ExecutionCostEntryCreate):
    id: UUID
    daily_report_id: UUID
    total_cents: int
    created_at: datetime


class DailyReportRead(StrictSchema):
    id: UUID
    project_id: UUID
    schedule_id: UUID
    report_date: date
    responsible: str
    weather: str
    working_hours: Decimal
    general_notes: str | None
    non_working_reason: str | None
    status: str
    corrects_report_id: UUID | None
    correction_reason: str | None
    published_at: datetime | None
    row_version: int
    created_at: datetime
    updated_at: datetime
    activities: list[DailyActivityEntryRead]
    costs: list[ExecutionCostEntryRead]

    @field_serializer("working_hours")
    def serialize_hours(self, value: Decimal) -> str:
        return format(value, ".6f")
