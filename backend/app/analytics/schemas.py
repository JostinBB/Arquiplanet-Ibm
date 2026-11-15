from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, field_serializer


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AnalyticsWarningRead(StrictSchema):
    code: str
    message: str


class EarnedValueRead(StrictSchema):
    bac_cents: int
    pv_cents: int
    ev_cents: int
    ac_cents: int
    sv_cents: int
    cv_cents: int
    spi: Decimal | None
    cpi: Decimal | None
    etc_cents: int | None
    eac_cents: int | None

    @field_serializer("spi", "cpi")
    def serialize_index(self, value: Decimal | None) -> str | None:
        return format(value, ".6f") if value is not None else None


class ForecastSummaryRead(StrictSchema):
    projected_finish: date | None
    warning_codes: list[str]


class AnalyticsAlertRead(StrictSchema):
    code: str
    severity: str
    title: str
    message: str
    activity_id: str | None = None
    report_id: str | None = None


class OverviewRead(StrictSchema):
    project_id: UUID
    schedule_id: UUID
    baseline_id: UUID | None
    status_date: date
    formula_version: str
    calculated_at: datetime
    warnings: list[AnalyticsWarningRead]
    earned_value: EarnedValueRead
    forecast: ForecastSummaryRead
    physical_percent: Decimal
    ppc_percent: Decimal | None
    alerts: list[AnalyticsAlertRead]

    @field_serializer("physical_percent")
    def serialize_physical(self, value: Decimal) -> str:
        return format(value, ".6f")

    @field_serializer("ppc_percent")
    def serialize_ppc(self, value: Decimal | None) -> str | None:
        return format(value, ".2f") if value is not None else None


class CurvePointRead(StrictSchema):
    on_date: date
    pv_cents: int
    ev_cents: int
    ac_cents: int


class CurveRead(StrictSchema):
    project_id: UUID
    schedule_id: UUID
    baseline_id: UUID | None
    status_date: date
    formula_version: str
    bucket: str
    warnings: list[AnalyticsWarningRead]
    points: list[CurvePointRead]


class ProductivityRead(StrictSchema):
    activity_id: UUID
    activity_name: str
    planned_productivity: Decimal | None
    observed_productivity: Decimal | None
    observations: int
    performance_percent: Decimal | None

    @field_serializer("planned_productivity", "observed_productivity")
    def serialize_quantity(self, value: Decimal | None) -> str | None:
        return format(value, ".6f") if value is not None else None

    @field_serializer("performance_percent")
    def serialize_percent(self, value: Decimal | None) -> str | None:
        return format(value, ".2f") if value is not None else None


class ActivityComparisonRead(StrictSchema):
    activity_id: UUID
    activity_name: str
    baseline_start: date | None
    baseline_finish: date | None
    forecast_start: date | None
    forecast_finish: date | None
    actual_start: date | None
    actual_finish: date | None
    warning_codes: list[str]


class ComparisonRead(StrictSchema):
    project_id: UUID
    schedule_id: UUID
    baseline_id: UUID | None
    status_date: date
    formula_version: str
    warnings: list[AnalyticsWarningRead]
    activities: list[ActivityComparisonRead]
