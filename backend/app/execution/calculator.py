from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from statistics import median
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


def activity_actual_states(
    activity_ids: Iterable[UUID], reports: Iterable[DailyReport]
) -> list[ActivityActualState]:
    ordered_reports = sorted(
        effective_reports(reports), key=lambda report: (report.report_date, report.created_at)
    )
    entries_by_activity: dict[UUID, list[tuple[date, object]]] = {
        activity_id: [] for activity_id in activity_ids
    }
    for report in ordered_reports:
        for entry in report.activities:
            if entry.activity_id in entries_by_activity:
                entries_by_activity[entry.activity_id].append((report.report_date, entry))

    states: list[ActivityActualState] = []
    for activity_id, dated_entries in entries_by_activity.items():
        started_dates = [
            entry_date
            for entry_date, entry in dated_entries
            if entry.entry_status in {"started", "worked", "completed"}
        ]
        completed_dates = [
            entry_date
            for entry_date, entry in dated_entries
            if entry.entry_status == "completed"
        ]
        cumulative = sum(
            (entry.quantity_today for _, entry in dated_entries), Decimal("0.000000")
        )
        positive_daily = [
            entry.quantity_today
            for _, entry in dated_entries[-5:]
            if entry.quantity_today > 0
        ]
        observed = (
            Decimal(median(positive_daily)).quantize(Decimal("0.000001"))
            if len(positive_daily) >= 3
            else None
        )
        latest = dated_entries[-1][1] if dated_entries else None
        if completed_dates:
            status = "completed"
        elif latest is not None and latest.entry_status == "suspended":
            status = "suspended"
        elif started_dates:
            status = "in_progress"
        else:
            status = "not_started"
        states.append(
            ActivityActualState(
                activity_id=activity_id,
                actual_start=min(started_dates) if started_dates else None,
                actual_finish=max(completed_dates) if completed_dates else None,
                cumulative_quantity=cumulative.quantize(Decimal("0.000001")),
                remaining_duration_days=(
                    latest.remaining_duration_days if latest is not None else None
                ),
                observed_productivity=observed,
                status=status,
            )
        )
    return states
