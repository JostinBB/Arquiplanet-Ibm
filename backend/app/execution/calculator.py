from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from app.execution.models import DailyReport


@dataclass(frozen=True, slots=True)
class ActivityActualState:
    activity_id: UUID
    actual_start: date | None
    actual_finish: date | None
    cumulative_quantity: Decimal
    remaining_duration_days: int | None
    observed_productivity: Decimal | None
    status: Literal["not_started", "in_progress", "suspended", "completed"]


def effective_reports(reports: Iterable[DailyReport]) -> list[DailyReport]:
    published = [report for report in reports if report.status == "published"]
    corrected_ids = {
        report.corrects_report_id
        for report in published
        if report.corrects_report_id is not None
    }
    return [report for report in published if report.id not in corrected_ids]
