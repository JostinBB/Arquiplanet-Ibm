from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analytics.calculator import (
    FORMULA_VERSION,
    AnalyticsAlert,
    CurvePoint,
    EarnedValueSnapshot,
    earned_value,
    median_recent_positive,
    productivity_alert,
)
from app.budgets.models import BudgetItem, BudgetSection
from app.core.errors import DomainError
from app.costs.calculator import item_total
from app.execution.calculator import activity_actual_states, effective_reports
from app.execution import repository as execution_repository
from app.inventory.models import InventoryDocument, InventoryMovement
from app.projects import repository as project_repository
from app.schedules import repository as schedule_repository
from app.schedules import service as schedule_service
from app.schedules.calculator import CalendarSpec, is_working_day


@dataclass(frozen=True, slots=True)
class AnalyticsContext:
    project: object
    schedule: object
    activities: list
    allocations: list
    budget_items: dict
    baseline: object | None
    reports: list
    material_rows: list
    calendar: CalendarSpec
    status_date: date


def _calendar_spec(calendar) -> CalendarSpec:
    return CalendarSpec(
        working_weekdays=frozenset(
            weekday.weekday for weekday in calendar.weekdays if weekday.is_working
        ),
        exceptions={item.exception_date: item.is_working for item in calendar.exceptions},
    )


def _load_context(
    session: Session, project_id: UUID, status_date: date
) -> AnalyticsContext:
    project = project_repository.get_project(
        session, project_id, include_archived=True
    )
    if project is None:
        raise DomainError("PROJECT_NOT_FOUND", "Obra no encontrada.", status_code=404)
    schedules = schedule_repository.list_schedules(
        session, project_id=project_id, include_archived=True
    )
    if not schedules:
        raise DomainError(
            "SCHEDULE_NOT_FOUND",
            "La obra todavía no tiene un cronograma.",
            status_code=404,
        )
    schedule = schedules[-1]
    snapshot = schedule_repository.load_schedule_snapshot_batch(session, [schedule])
    activities = snapshot.activities
    allocations = snapshot.allocations
    item_ids = {allocation.budget_item_id for allocation in allocations}
    budget_items = {
        item.id: item
        for item in session.scalars(
            select(BudgetItem).where(BudgetItem.id.in_(item_ids or [UUID(int=0)]))
        ).all()
    }
    baselines = schedule_repository.list_baselines(session, schedule.id)
    baseline = baselines[-1] if baselines else None
    reports = execution_repository.published_reports_through(
        session, schedule.id, status_date
    )
    material_rows = session.execute(
        select(
            InventoryDocument.occurred_on,
            InventoryMovement.quantity_delta,
            InventoryMovement.total_cost_cents,
            InventoryMovement.id,
        )
        .join(
            InventoryMovement,
            InventoryMovement.document_id == InventoryDocument.id,
        )
        .join(BudgetItem, BudgetItem.id == InventoryMovement.budget_item_id)
        .join(BudgetSection, BudgetSection.id == BudgetItem.section_id)
        .where(
            BudgetSection.budget_id == schedule.budget_id,
            InventoryDocument.status.in_(("posted", "reversed")),
            InventoryDocument.occurred_on <= status_date,
        )
        .order_by(InventoryDocument.occurred_on, InventoryMovement.id)
    ).all()
    calendar = schedule_repository.get_calendar(session, schedule.work_calendar_id)
    if calendar is None:
        raise DomainError("CALENDAR_NOT_FOUND", "Calendario no encontrado.", status_code=404)
    return AnalyticsContext(
        project=project,
        schedule=schedule,
        activities=activities,
        allocations=allocations,
        budget_items=budget_items,
        baseline=baseline,
        reports=reports,
        material_rows=material_rows,
        calendar=_calendar_spec(calendar),
        status_date=status_date,
    )


def _working_days(start: date, finish: date, calendar: CalendarSpec) -> list[date]:
    if finish < start:
        return []
    days: list[date] = []
    current = start
    while current <= finish:
        if is_working_day(current, calendar):
            days.append(current)
        current += timedelta(days=1)
    return days


def _activity_bac(context: AnalyticsContext) -> dict[UUID, int]:
    values: dict[UUID, int] = {activity.id: 0 for activity in context.activities}
    for allocation in context.allocations:
        item = context.budget_items.get(allocation.budget_item_id)
        if item is not None:
            values[allocation.activity_id] += item_total(
                item.unit_price_cents, allocation.allocated_quantity
            )
    return values


def _planned_value(
    context: AnalyticsContext, through_date: date, bac_by_activity: dict[UUID, int]
) -> int:
    if context.baseline is None:
        return 0
    total = 0
    for baseline_activity in context.baseline.activities:
        bac = bac_by_activity.get(baseline_activity.activity_id, 0)
        if (
            bac == 0
            or baseline_activity.planned_start is None
            or baseline_activity.planned_finish is None
        ):
            continue
        days = _working_days(
            baseline_activity.planned_start,
            baseline_activity.planned_finish,
            context.calendar,
        )
        if not days:
            continue
        elapsed = sum(day <= through_date for day in days)
        total += item_total(bac, Decimal(elapsed) / Decimal(len(days)))
    return total


def _actual_cost(context: AnalyticsContext, through_date: date) -> int:
    manual = sum(
        cost.total_cents
        for report in effective_reports(
            report for report in context.reports if report.report_date <= through_date
        )
        for cost in report.costs
    )
    materials = 0
    for row in context.material_rows:
        if row.occurred_on > through_date:
            continue
        if row.total_cost_cents is None:
            continue
        # A stock exit is an incurred cost; a return/reversal reduces it.
        sign = 1 if row.quantity_delta < 0 else -1
        materials += sign * int(row.total_cost_cents)
    return max(manual + materials, 0)


def _metrics(context: AnalyticsContext, through_date: date) -> tuple[EarnedValueSnapshot, Decimal]:
    bac_by_activity = _activity_bac(context)
    bac = sum(bac_by_activity.values()) if context.baseline is not None else 0
    pv = _planned_value(context, through_date, bac_by_activity)
    reports = [report for report in context.reports if report.report_date <= through_date]
    states = {
        state.activity_id: state
        for state in activity_actual_states(
            (activity.id for activity in context.activities), reports
        )
    }
    baseline_quantities = (
        {
            activity.activity_id: activity.planned_quantity
            for activity in context.baseline.activities
        }
        if context.baseline is not None
        else {}
    )
    ev = 0
    planned_quantity_total = Decimal("0")
    earned_quantity_total = Decimal("0")
    for activity in context.activities:
        planned = baseline_quantities.get(activity.id) or activity.planned_quantity
        if planned is None or planned <= 0:
            continue
        actual = states[activity.id].cumulative_quantity
        progress = min(actual / planned, Decimal("1"))
        ev += item_total(bac_by_activity.get(activity.id, 0), progress)
        planned_quantity_total += planned
        earned_quantity_total += min(actual, planned)
    physical = (
        (earned_quantity_total / planned_quantity_total * Decimal(100)).quantize(
            Decimal("0.000001"), rounding=ROUND_HALF_UP
        )
        if planned_quantity_total > 0
        else Decimal("0.000000")
    )
    return earned_value(bac, pv, ev, _actual_cost(context, through_date)), physical


def _warnings(context: AnalyticsContext) -> list[dict[str, str]]:
    warnings: list[dict[str, str]] = []
    if context.baseline is None:
        warnings.append({
            "code": "BASELINE_REQUIRED_FOR_PLANNED_VALUE",
            "message": "Guarda una línea base para calcular plan, SPI y curva S.",
        })
    if any(row.total_cost_cents is None for row in context.material_rows):
        warnings.append({
            "code": "MATERIAL_COST_MISSING",
            "message": "Hay movimientos históricos sin costo; no se inventó un precio.",
        })
    return warnings


def _alerts(metrics: EarnedValueSnapshot) -> list[AnalyticsAlert]:
    alerts: list[AnalyticsAlert] = []
    if metrics.spi is not None and metrics.spi < Decimal("0.900000"):
        alerts.append(AnalyticsAlert(
            code="SCHEDULE_PERFORMANCE_LOW",
            severity="critical",
            title="Avance menor al plan",
            message="El SPI es menor a 0,90. Revisa actividades críticas y restricciones.",
        ))
    if metrics.cpi is not None and metrics.cpi < Decimal("0.900000"):
        alerts.append(AnalyticsAlert(
            code="COST_PERFORMANCE_LOW",
            severity="warning",
            title="Costo mayor al valor producido",
            message="El CPI es menor a 0,90. Revisa consumos y costos del parte.",
        ))
    return alerts


def overview(session: Session, project_id: UUID, status_date: date) -> dict:
    context = _load_context(session, project_id, status_date)
    metrics, physical = _metrics(context, status_date)
    forecast = schedule_service.forecast_schedule(session, context.schedule.id, status_date)
    ppc_rows = schedule_service.ppc_summary(session, context.schedule.id)
    ppc = ppc_rows[-1]["ppc_percent"] if ppc_rows else None
    alerts = _alerts(metrics)
    return {
        "project_id": context.project.id,
        "schedule_id": context.schedule.id,
        "baseline_id": context.baseline.id if context.baseline is not None else None,
        "status_date": status_date,
        "formula_version": FORMULA_VERSION,
        "calculated_at": datetime.now(UTC),
        "warnings": _warnings(context),
        "earned_value": metrics,
        "forecast": {
            "projected_finish": forecast["projected_finish"],
            "warning_codes": forecast["warning_codes"],
        },
        "physical_percent": physical,
        "ppc_percent": ppc,
        "alerts": alerts,
    }


def alerts(session: Session, project_id: UUID, status_date: date) -> list[AnalyticsAlert]:
    context = _load_context(session, project_id, status_date)
    metrics, _ = _metrics(context, status_date)
    result = _alerts(metrics)
    reports = effective_reports(context.reports)
    entries_by_activity: dict[UUID, list[Decimal]] = {}
    for report in reports:
        for entry in report.activities:
            entries_by_activity.setdefault(entry.activity_id, []).append(entry.quantity_today)
    for activity in context.activities:
        alert = productivity_alert(
            activity.daily_productivity, entries_by_activity.get(activity.id, [])
        )
        if alert is not None:
            result.append(AnalyticsAlert(
                code=alert.code,
                severity=alert.severity,
                title=alert.title,
                message=alert.message,
                activity_id=str(activity.id),
            ))
    order = {"critical": 0, "warning": 1, "info": 2}
    return sorted(result, key=lambda item: (order[item.severity], item.code))


def curve(
    session: Session, project_id: UUID, status_date: date, bucket: str
) -> dict:
    context = _load_context(session, project_id, status_date)
    starts = (
        [activity.planned_start for activity in context.baseline.activities if activity.planned_start]
        if context.baseline is not None
        else []
    )
    start = min(starts) if starts else status_date
    points: list[CurvePoint] = []
    current = start
    while current <= status_date:
        metrics, _ = _metrics(context, current)
        points.append(CurvePoint(current, metrics.pv_cents, metrics.ev_cents, metrics.ac_cents))
        current += timedelta(days=1)
    if bucket == "week":
        last_by_week: dict[date, CurvePoint] = {}
        for point in points:
            week_start = point.on_date - timedelta(days=point.on_date.weekday())
            last_by_week[week_start] = CurvePoint(
                week_start, point.pv_cents, point.ev_cents, point.ac_cents
            )
        points = [last_by_week[key] for key in sorted(last_by_week)]
    return {
        "project_id": context.project.id,
        "schedule_id": context.schedule.id,
        "baseline_id": context.baseline.id if context.baseline is not None else None,
        "status_date": status_date,
        "formula_version": FORMULA_VERSION,
        "bucket": bucket,
        "warnings": _warnings(context),
        "points": points,
    }


def productivity(session: Session, project_id: UUID, status_date: date) -> list[dict]:
    context = _load_context(session, project_id, status_date)
    reports = effective_reports(context.reports)
    values: dict[UUID, list[Decimal]] = {}
    for report in reports:
        for entry in report.activities:
            if entry.quantity_today > 0:
                values.setdefault(entry.activity_id, []).append(entry.quantity_today)
    result = []
    for activity in context.activities:
        observed = median_recent_positive(values.get(activity.id, []))
        performance = (
            (observed / activity.daily_productivity * Decimal(100)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            if observed is not None and activity.daily_productivity
            else None
        )
        result.append({
            "activity_id": activity.id,
            "activity_name": activity.name,
            "planned_productivity": activity.daily_productivity,
            "observed_productivity": observed,
            "observations": len(values.get(activity.id, [])),
            "performance_percent": performance,
        })
    return result


def comparison(session: Session, project_id: UUID, status_date: date) -> dict:
    context = _load_context(session, project_id, status_date)
    forecast = schedule_service.forecast_schedule(session, context.schedule.id, status_date)
    forecast_by_id = {item["activity_id"]: item for item in forecast["activities"]}
    baseline_by_id = (
        {activity.activity_id: activity for activity in context.baseline.activities}
        if context.baseline is not None
        else {}
    )
    return {
        "project_id": context.project.id,
        "schedule_id": context.schedule.id,
        "baseline_id": context.baseline.id if context.baseline is not None else None,
        "status_date": status_date,
        "formula_version": FORMULA_VERSION,
        "warnings": _warnings(context),
        "activities": [
            {
                "activity_id": activity.id,
                "activity_name": activity.name,
                "baseline_start": getattr(baseline_by_id.get(activity.id), "planned_start", None),
                "baseline_finish": getattr(baseline_by_id.get(activity.id), "planned_finish", None),
                "forecast_start": forecast_by_id[activity.id]["forecast_start"],
                "forecast_finish": forecast_by_id[activity.id]["forecast_finish"],
                "actual_start": forecast_by_id[activity.id]["actual_start"],
                "actual_finish": forecast_by_id[activity.id]["actual_finish"],
                "warning_codes": forecast_by_id[activity.id]["warning_codes"],
            }
            for activity in context.activities
        ],
    }
