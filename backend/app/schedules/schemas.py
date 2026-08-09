from datetime import date, datetime
from decimal import Decimal, InvalidOperation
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


ActivityType = Literal["activity", "milestone"]
DependencyType = Literal["FS", "SS", "FF", "SF"]
ConstraintStatus = Literal["open", "released"]
CommitmentStatus = Literal["planned", "completed", "not_completed", "withdrawn"]
FailureReason = Literal[
    "materiales",
    "mano_de_obra",
    "equipos",
    "informacion",
    "prerrequisito",
    "clima",
    "calidad",
    "otro",
]


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _fixed_decimal(value, *, places: int, field_name: str) -> Decimal:
    if not isinstance(value, str):
        raise ValueError(f"{field_name} debe enviarse como texto decimal.")
    try:
        parsed = Decimal(value)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"{field_name} no es un decimal válido.") from exc
    if not parsed.is_finite() or parsed.as_tuple().exponent < -places:
        raise ValueError(f"{field_name} admite máximo {places} decimales.")
    return parsed


def _clean_text(value: str, label: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError(f"{label} es obligatorio.")
    return normalized


class WorkCalendarCreate(StrictSchema):
    project_id: UUID
    name: str = Field(min_length=1, max_length=255)
    hours_per_day: Decimal = Decimal("8.000000")
    timezone: str = Field(default="America/Guayaquil", min_length=1, max_length=64)
    working_weekdays: list[int] = Field(default_factory=lambda: [0, 1, 2, 3, 4])
    is_default: bool | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_text(value, "El nombre")

    @field_validator("hours_per_day", mode="before")
    @classmethod
    def validate_hours(cls, value):
        if isinstance(value, Decimal):
            return value
        parsed = _fixed_decimal(value, places=6, field_name="Las horas por día")
        if parsed <= 0:
            raise ValueError("Las horas por día deben ser positivas.")
        return parsed

    @field_validator("working_weekdays")
    @classmethod
    def validate_weekdays(cls, value: list[int]) -> list[int]:
        if len(set(value)) != len(value) or any(day < 0 or day > 6 for day in value):
            raise ValueError("Los días laborables deben ser únicos y estar entre 0 y 6.")
        if not value:
            raise ValueError("Debe existir al menos un día laborable.")
        return sorted(value)


class WorkCalendarUpdate(StrictSchema):
    row_version: StrictInt = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    hours_per_day: Decimal | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    working_weekdays: list[int] | None = None
    is_default: bool | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return _clean_text(value, "El nombre") if value is not None else None

    @field_validator("hours_per_day", mode="before")
    @classmethod
    def validate_hours(cls, value):
        if value is None:
            return value
        parsed = _fixed_decimal(value, places=6, field_name="Las horas por día")
        if parsed <= 0:
            raise ValueError("Las horas por día deben ser positivas.")
        return parsed

    @field_validator("working_weekdays")
    @classmethod
    def validate_weekdays(cls, value: list[int] | None) -> list[int] | None:
        if value is None:
            return value
        if not value or len(set(value)) != len(value) or any(day < 0 or day > 6 for day in value):
            raise ValueError("Los días laborables deben ser únicos y estar entre 0 y 6.")
        return sorted(value)

    @model_validator(mode="after")
    def required_updates_cannot_be_null(self):
        for field in (
            "name",
            "hours_per_day",
            "timezone",
            "working_weekdays",
            "is_default",
        ):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} no puede ser nulo.")
        return self


class WorkCalendarExceptionCreate(StrictSchema):
    exception_date: date
    is_working: bool
    description: str = Field(min_length=1, max_length=255)

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str) -> str:
        return _clean_text(value, "La descripción")


class WorkCalendarWeekdayRead(StrictSchema):
    weekday: int
    is_working: bool


class WorkCalendarExceptionRead(StrictSchema):
    id: UUID
    exception_date: date
    is_working: bool
    description: str


class WorkCalendarRead(StrictSchema):
    id: UUID
    project_id: UUID
    name: str
    hours_per_day: Decimal
    timezone: str
    is_default: bool
    row_version: int
    archived_at: datetime | None
    weekdays: list[WorkCalendarWeekdayRead]
    exceptions: list[WorkCalendarExceptionRead]

    @field_serializer("hours_per_day")
    def serialize_hours(self, value: Decimal) -> str:
        return format(value, ".6f")


class ScheduleCreate(StrictSchema):
    budget_id: UUID
    name: str = Field(min_length=1, max_length=255)
    start_date: date
    work_calendar_id: UUID | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_text(value, "El nombre")


class ScheduleFromBudget(ScheduleCreate):
    budget_item_ids: list[UUID] = Field(min_length=1)

    @field_validator("budget_item_ids")
    @classmethod
    def unique_items(cls, value: list[UUID]) -> list[UUID]:
        if len(set(value)) != len(value):
            raise ValueError("Cada partida solo puede seleccionarse una vez.")
        return value


class ActivityCreate(StrictSchema):
    name: str = Field(min_length=1, max_length=255)
    parent_id: UUID | None = None
    work_calendar_id: UUID | None = None
    activity_type: ActivityType = "activity"
    planned_quantity: Decimal | None = None
    daily_productivity: Decimal | None = None
    crews: StrictInt = Field(default=1, ge=1)
    duration_days: StrictInt | None = Field(default=None, ge=0)
    sort_order: StrictInt | None = Field(default=None, ge=0)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _clean_text(value, "El nombre")

    @field_validator("planned_quantity", "daily_productivity", mode="before")
    @classmethod
    def validate_quantities(cls, value, info):
        if value is None:
            return value
        parsed = _fixed_decimal(
            value,
            places=6,
            field_name="La cantidad" if info.field_name == "planned_quantity" else "El rendimiento",
        )
        if parsed <= 0:
            raise ValueError("La cantidad y el rendimiento deben ser positivos.")
        return parsed

    @model_validator(mode="after")
    def validate_duration_source(self):
        if self.activity_type == "milestone" and self.duration_days not in (None, 0):
            raise ValueError("Un hito siempre tiene duración cero.")
        if self.activity_type == "activity" and self.duration_days == 0:
            raise ValueError("Una actividad debe durar al menos un día; use hito para duración cero.")
        if self.duration_days is not None and self.daily_productivity is not None:
            raise ValueError("Use una duración manual o un rendimiento, no ambos.")
        return self


class ActivityUpdate(StrictSchema):
    row_version: StrictInt = Field(ge=1)
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: UUID | None = None
    work_calendar_id: UUID | None = None
    activity_type: ActivityType | None = None
    planned_quantity: Decimal | None = None
    daily_productivity: Decimal | None = None
    crews: StrictInt | None = Field(default=None, ge=1)
    duration_days: StrictInt | None = Field(default=None, ge=0)
    sort_order: StrictInt | None = Field(default=None, ge=0)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        return _clean_text(value, "El nombre") if value is not None else None

    @field_validator("planned_quantity", "daily_productivity", mode="before")
    @classmethod
    def validate_quantities(cls, value, info):
        if value is None:
            return value
        parsed = _fixed_decimal(
            value,
            places=6,
            field_name="La cantidad" if info.field_name == "planned_quantity" else "El rendimiento",
        )
        if parsed <= 0:
            raise ValueError("La cantidad y el rendimiento deben ser positivos.")
        return parsed

    @model_validator(mode="after")
    def required_updates_cannot_be_null(self):
        for field in ("name", "activity_type", "crews", "sort_order"):
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} no puede ser nulo.")
        if self.duration_days is not None and self.daily_productivity is not None:
            raise ValueError("Use una duración manual o un rendimiento, no ambos.")
        return self


class DependencyCreate(StrictSchema):
    predecessor_id: UUID
    successor_id: UUID
    dependency_type: DependencyType = "FS"
    lag_days: StrictInt = 0

    @model_validator(mode="after")
    def not_self(self):
        if self.predecessor_id == self.successor_id:
            raise ValueError("Una actividad no puede depender de sí misma.")
        return self


class BaselineCreate(StrictSchema):
    name: str = Field(min_length=1, max_length=255)
    reason: str = Field(min_length=1)

    @field_validator("name", "reason")
    @classmethod
    def normalize_text(cls, value: str, info) -> str:
        return _clean_text(value, "El nombre" if info.field_name == "name" else "El motivo")


class ProgressCreate(StrictSchema):
    activity_id: UUID
    entry_date: date
    cumulative_quantity: Decimal
    cumulative_percent: Decimal
    observation: str | None = None
    supersedes_entry_id: UUID | None = None

    @field_validator("cumulative_quantity", mode="before")
    @classmethod
    def validate_quantity(cls, value):
        parsed = _fixed_decimal(value, places=6, field_name="La cantidad acumulada")
        if parsed < 0:
            raise ValueError("La cantidad acumulada no puede ser negativa.")
        return parsed

    @field_validator("cumulative_percent", mode="before")
    @classmethod
    def validate_percent(cls, value):
        parsed = _fixed_decimal(value, places=2, field_name="El porcentaje acumulado")
        if parsed < 0 or parsed > 100:
            raise ValueError("El porcentaje acumulado debe estar entre 0 y 100.")
        return parsed


class ConstraintCreate(StrictSchema):
    activity_id: UUID
    constraint_type: str = Field(min_length=1, max_length=50)
    description: str = Field(min_length=1)
    responsible: str = Field(min_length=1, max_length=255)
    required_by: date

    @field_validator("constraint_type", "description", "responsible")
    @classmethod
    def normalize_text(cls, value: str, info) -> str:
        labels = {
            "constraint_type": "El tipo",
            "description": "La descripción",
            "responsible": "El responsable",
        }
        return _clean_text(value, labels[info.field_name])


class ConstraintUpdate(StrictSchema):
    status: ConstraintStatus
    released_on: date | None = None

    @model_validator(mode="after")
    def release_requires_date(self):
        if self.status == "released" and self.released_on is None:
            raise ValueError("Una restricción liberada requiere fecha de liberación.")
        if self.status == "open" and self.released_on is not None:
            raise ValueError("Una restricción abierta no puede tener fecha de liberación.")
        return self


class WeeklyPlanCreate(StrictSchema):
    week_start: date
    notes: str | None = None

    @field_validator("week_start")
    @classmethod
    def monday_only(cls, value: date) -> date:
        if value.weekday() != 0:
            raise ValueError("El plan semanal debe iniciar un lunes.")
        return value


class CommitmentCreate(StrictSchema):
    activity_id: UUID
    committed_quantity: Decimal | None = None
    notes: str | None = None

    @field_validator("committed_quantity", mode="before")
    @classmethod
    def validate_quantity(cls, value):
        if value is None:
            return value
        parsed = _fixed_decimal(value, places=6, field_name="La cantidad comprometida")
        if parsed < 0:
            raise ValueError("La cantidad comprometida no puede ser negativa.")
        return parsed


class CommitmentUpdate(StrictSchema):
    status: CommitmentStatus
    failure_reason: FailureReason | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def failed_commitment_requires_reason(self):
        if self.status == "not_completed" and self.failure_reason is None:
            raise ValueError("Un compromiso no completado requiere una causa.")
        if self.status != "not_completed" and self.failure_reason is not None:
            raise ValueError("La causa solo corresponde a un compromiso no completado.")
        return self


class ActivityBudgetItemRead(StrictSchema):
    activity_id: UUID
    budget_item_id: UUID
    allocated_quantity: Decimal

    @field_serializer("allocated_quantity")
    def serialize_quantity(self, value: Decimal) -> str:
        return format(value, ".6f")


class ActivityRead(StrictSchema):
    id: UUID
    schedule_id: UUID
    parent_id: UUID | None
    work_calendar_id: UUID | None
    name: str
    activity_type: str
    planned_start: date | None
    planned_finish: date | None
    duration_days: int | None
    planned_quantity: Decimal | None
    daily_productivity: Decimal | None
    crews: int
    duration_source: str
    early_start: date | None
    early_finish: date | None
    late_start: date | None
    late_finish: date | None
    total_float_days: int | None
    is_critical: bool
    status: str
    sort_order: int
    row_version: int

    @field_serializer("planned_quantity", "daily_productivity")
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return format(value, ".6f") if value is not None else None


class DependencyRead(StrictSchema):
    id: UUID
    predecessor_id: UUID
    successor_id: UUID
    dependency_type: str
    lag_days: int


class BaselineActivityRead(StrictSchema):
    activity_id: UUID
    activity_name: str
    planned_start: date | None
    planned_finish: date | None
    duration_days: int | None
    planned_quantity: Decimal | None

    @field_serializer("planned_quantity")
    def serialize_quantity(self, value: Decimal | None) -> str | None:
        return format(value, ".6f") if value is not None else None


class BaselineRead(StrictSchema):
    id: UUID
    schedule_id: UUID
    number: int
    name: str
    reason: str
    created_at: datetime
    activities: list[BaselineActivityRead]


class ProgressRead(StrictSchema):
    id: UUID
    activity_id: UUID
    entry_date: date
    cumulative_quantity: Decimal
    cumulative_percent: Decimal
    observation: str | None
    supersedes_entry_id: UUID | None
    created_at: datetime

    @field_serializer("cumulative_quantity")
    def serialize_quantity(self, value: Decimal) -> str:
        return format(value, ".6f")

    @field_serializer("cumulative_percent")
    def serialize_percent(self, value: Decimal) -> str:
        return format(value, ".2f")


class ConstraintRead(StrictSchema):
    id: UUID
    activity_id: UUID
    constraint_type: str
    description: str
    responsible: str
    required_by: date
    status: str
    released_on: date | None


class CommitmentRead(StrictSchema):
    id: UUID
    weekly_plan_id: UUID
    activity_id: UUID
    committed_quantity: Decimal | None
    status: str
    failure_reason: str | None
    notes: str | None

    @field_serializer("committed_quantity")
    def serialize_quantity(self, value: Decimal | None) -> str | None:
        return format(value, ".6f") if value is not None else None


class WeeklyPlanRead(StrictSchema):
    id: UUID
    schedule_id: UUID
    week_start: date
    window_end: date
    status: str
    notes: str | None
    locked_at: datetime | None
    commitments: list[CommitmentRead]


class ScheduleRead(StrictSchema):
    id: UUID
    budget_id: UUID
    project_id: UUID
    work_calendar_id: UUID
    name: str
    start_date: date
    status: str
    row_version: int
    archived_at: datetime | None
    activities: list[ActivityRead]
    activity_budget_items: list[ActivityBudgetItemRead]
    dependencies: list[DependencyRead]
    baselines: list[BaselineRead]
    progress_entries: list[ProgressRead]
    constraints: list[ConstraintRead]
    weekly_plans: list[WeeklyPlanRead]


class PpcRead(StrictSchema):
    weekly_plan_id: UUID
    week_start: date
    completed: int
    not_completed: int
    ppc_percent: Decimal | None

    @field_serializer("ppc_percent")
    def serialize_percent(self, value: Decimal | None) -> str | None:
        return format(value, ".2f") if value is not None else None


class ActivityActualStateRead(StrictSchema):
    activity_id: UUID
    actual_start: date | None
    actual_finish: date | None
    cumulative_quantity: Decimal
    remaining_duration_days: int | None
    observed_productivity: Decimal | None
    status: str

    @field_serializer("cumulative_quantity", "observed_productivity")
    def serialize_decimal(self, value: Decimal | None) -> str | None:
        return format(value, ".6f") if value is not None else None


class ForecastRequest(StrictSchema):
    status_date: date


class ForecastActivityRead(StrictSchema):
    activity_id: UUID
    actual_start: date | None
    actual_finish: date | None
    forecast_start: date | None
    forecast_finish: date | None
    remaining_duration_days: int
    calendar_source: str
    warning_codes: list[str]


class ForecastRead(StrictSchema):
    schedule_id: UUID
    status_date: date
    projected_finish: date | None
    activities: list[ForecastActivityRead]
    warning_codes: list[str]
