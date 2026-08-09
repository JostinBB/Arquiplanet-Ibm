from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_serializer,
    field_validator,
    model_validator,
)

from app.clients.schemas import ClientCreate, ClientSummary
from app.templates.schemas import ProjectTypeRead


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectCreate(BaseModel):
    code: str | None = Field(default=None, min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    client_id: UUID | None = None
    responsible_name: str | None = Field(default=None, max_length=255)
    project_type_id: UUID | None = None
    approx_area: Decimal | None = Field(
        default=None, gt=0, max_digits=18, decimal_places=6
    )
    floor_count: int | None = Field(default=None, gt=0)
    tentative_start_date: date | None = None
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
    client_id: UUID | None = None
    responsible_name: str | None = Field(default=None, min_length=1, max_length=255)
    project_type_id: UUID | None = None
    approx_area: Decimal | None = Field(
        default=None, gt=0, max_digits=18, decimal_places=6
    )
    floor_count: int | None = Field(default=None, gt=0)
    tentative_start_date: date | None = None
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
    client_id: UUID | None
    client: ClientSummary | None
    responsible_name: str | None
    project_type_id: UUID | None
    project_type: ProjectTypeRead | None
    approx_area: Decimal | None
    floor_count: int | None
    tentative_start_date: date | None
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
    needs_profile_completion: bool


class ProjectOnboardingCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    client_id: UUID | None = None
    new_client: ClientCreate | None = None
    responsible_name: str = Field(min_length=1, max_length=255)
    project_type_id: UUID
    parish_id: UUID
    address: str | None = None
    approx_area: Decimal | None = Field(
        default=None, gt=0, max_digits=18, decimal_places=6
    )
    floor_count: int | None = Field(default=None, gt=0)
    tentative_start_date: date | None = None
    base_date: date
    template_id: UUID | None = None

    @field_validator("name", "responsible_name")
    @classmethod
    def normalize_required_text(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Este campo es obligatorio.")
        return normalized

    @model_validator(mode="after")
    def exactly_one_client_source(self):
        if (self.client_id is None) == (self.new_client is None):
            raise ValueError("Selecciona un cliente o crea uno nuevo.")
        return self


class ProjectOnboardingRead(BaseModel):
    project: ProjectRead
    default_calendar_id: UUID
    initial_budget_id: UUID | None
    applied_template_id: UUID | None


class UpcomingActivityRead(BaseModel):
    id: UUID
    name: str
    planned_start: date | None
    planned_finish: date | None
    forecast_start: date | None
    forecast_finish: date | None
    is_critical: bool
    status: str


class ProjectAlertRead(BaseModel):
    code: str
    severity: str
    title: str
    message: str


class ProjectDashboardRead(BaseModel):
    project_id: UUID
    as_of: date
    budget_total_cents: int | None
    physical_progress_percent: Decimal | None
    economic_progress_percent: Decimal | None
    planned_start: date | None
    forecast_finish: date | None
    delay_days: int | None
    upcoming_activities: list[UpcomingActivityRead]
    alerts: list[ProjectAlertRead]
    warning_codes: list[str]

    @field_serializer("physical_progress_percent", "economic_progress_percent")
    def serialize_percent(self, value: Decimal | None) -> str | None:
        return format(value, ".6f") if value is not None else None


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
