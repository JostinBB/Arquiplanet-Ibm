from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy.orm import Session

from app.analytics import service as analytics_service
from app.budgets import repository as budget_repository
from app.projects import service as project_service
from app.projects.schemas import ProjectDashboardRead
from app.schedules import repository as schedule_repository
from app.schedules import service as schedule_service


def _relevant_budget(session: Session, project_id: UUID, schedule):
    if schedule is not None:
        return budget_repository.get_budget(session, schedule.budget_id)
    budgets = budget_repository.list_budgets(session, project_id=project_id)
    if not budgets:
        return None
    return max(
        budgets,
        key=lambda budget: (
            budget.status == "published",
            budget.published_at is not None,
            budget.revision_number,
            budget.created_at,
            budget.id,
        ),
    )


def _active_schedule(session: Session, project_id: UUID):
    schedules = schedule_repository.list_schedules(session, project_id=project_id)
    if not schedules:
        return None
    active = [schedule for schedule in schedules if schedule.status == "active"]
    return (active or schedules)[-1]


def _append_once(values: list[str], code: str) -> None:
    if code not in values:
        values.append(code)


def get_project_dashboard(
    session: Session,
    project_id: UUID,
    as_of: date,
) -> ProjectDashboardRead:
    """Compose a read-only view from the authoritative domain calculations."""
    project_service.require_project(session, project_id)
    warnings: list[str] = []
    schedule = _active_schedule(session, project_id)
    budget = _relevant_budget(session, project_id, schedule)
    if budget is None:
        _append_once(warnings, "BUDGET_MISSING")
    if schedule is None:
        _append_once(warnings, "SCHEDULE_MISSING")
        return ProjectDashboardRead(
            project_id=project_id,
            as_of=as_of,
            budget_total_cents=budget.total_cents if budget is not None else None,
            physical_progress_percent=None,
            economic_progress_percent=None,
            planned_start=None,
            forecast_finish=None,
            delay_days=None,
            upcoming_activities=[],
            alerts=[],
            warning_codes=warnings,
        )

    overview = analytics_service.overview(session, project_id, as_of)
    forecast = schedule_service.forecast_schedule(session, schedule.id, as_of)
    for warning in overview["warnings"]:
        _append_once(warnings, warning["code"])
    for code in forecast["warning_codes"]:
        _append_once(warnings, code)

    baselines = schedule_repository.list_baselines(session, schedule.id)
    baseline = baselines[-1] if baselines else None
    if baseline is None:
        _append_once(warnings, "BASELINE_MISSING")

    forecast_finish = forecast["projected_finish"]
    baseline_finishes = (
        [item.planned_finish for item in baseline.activities if item.planned_finish]
        if baseline is not None
        else []
    )
    baseline_finish = max(baseline_finishes) if baseline_finishes else None
    delay_days = (
        (forecast_finish - baseline_finish).days
        if forecast_finish is not None and baseline_finish is not None
        else None
    )

    snapshot = schedule_repository.load_schedule_snapshot_batch(session, [schedule])
    forecast_by_id = {
        item["activity_id"]: item for item in forecast["activities"]
    }
    upcoming = []
    for activity in snapshot.activities:
        item = forecast_by_id.get(activity.id)
        if item is None or item["actual_finish"] is not None:
            continue
        relevant_date = item["forecast_start"] or activity.planned_start
        if relevant_date is not None and relevant_date < as_of:
            finish = item["forecast_finish"] or activity.planned_finish
            if finish is not None and finish < as_of:
                continue
        upcoming.append(
            {
                "id": activity.id,
                "name": activity.name,
                "planned_start": activity.planned_start,
                "planned_finish": activity.planned_finish,
                "forecast_start": item["forecast_start"],
                "forecast_finish": item["forecast_finish"],
                "is_critical": activity.is_critical,
                "status": activity.status,
            }
        )
    upcoming.sort(
        key=lambda item: (
            item["forecast_start"] or item["planned_start"] or date.max,
            item["name"],
            item["id"],
        )
    )

    economic = None
    if budget is not None and budget.total_cents > 0:
        economic = (
            Decimal(overview["earned_value"].ac_cents)
            / Decimal(budget.total_cents)
            * Decimal(100)
        ).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
    elif budget is not None:
        _append_once(warnings, "BUDGET_TOTAL_ZERO")

    return ProjectDashboardRead(
        project_id=project_id,
        as_of=as_of,
        budget_total_cents=budget.total_cents if budget is not None else None,
        physical_progress_percent=overview["physical_percent"],
        economic_progress_percent=economic,
        planned_start=schedule.start_date,
        forecast_finish=forecast_finish,
        delay_days=delay_days,
        upcoming_activities=upcoming[:5],
        alerts=[
            {
                "code": alert.code,
                "severity": alert.severity,
                "title": alert.title,
                "message": alert.message,
            }
            for alert in overview["alerts"]
        ],
        warning_codes=warnings,
    )
