from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.budgets.models import Budget, BudgetItem, BudgetSection
from app.core.audit import write_audit_event
from app.core.errors import DomainError
from app.costs.calculator import item_total
from app.execution import repository
from app.execution.calculator import activity_actual_states
from app.execution.models import DailyActivityEntry, DailyReport, ExecutionCostEntry
from app.execution.schemas import DailyReportCreate, DailyReportUpdate
from app.projects import repository as project_repository
from app.schedules import repository as schedule_repository
from app.schedules.calculator import CalendarSpec, is_working_day
from app.schedules.models import ScheduleActivity


def _snapshot(report: DailyReport) -> dict[str, object]:
    return {
        "id": report.id,
        "project_id": report.project_id,
        "schedule_id": report.schedule_id,
        "report_date": report.report_date,
        "status": report.status,
        "corrects_report_id": report.corrects_report_id,
        "row_version": report.row_version,
    }


def _require_report(
    session: Session, report_id: UUID, *, for_update: bool = False
) -> DailyReport:
    report = repository.get_report(session, report_id, for_update=for_update)
    if report is None:
        raise DomainError(
            "DAILY_REPORT_NOT_FOUND", "Parte diario no encontrado.", status_code=404
        )
    return report


def _require_draft(report: DailyReport) -> None:
    if report.status != "draft":
        raise DomainError(
            "DAILY_REPORT_IMMUTABLE",
            "Un parte publicado no se edita; crea una corrección.",
            status_code=409,
        )


def _lock_scope(session: Session, project_id: UUID, schedule_id: UUID):
    project = project_repository.get_project(session, project_id, for_update=True)
    if project is None:
        raise DomainError("PROJECT_NOT_FOUND", "Obra no encontrada.", status_code=404)
    if project.archived_at is not None:
        raise DomainError("PROJECT_ARCHIVED", "La obra está archivada.", status_code=409)
    schedule = schedule_repository.get_schedule(session, schedule_id, for_update=True)
    if schedule is None:
        raise DomainError("SCHEDULE_NOT_FOUND", "Cronograma no encontrado.", status_code=404)
    schedule_project_id = session.scalar(
        select(Budget.project_id).where(Budget.id == schedule.budget_id)
    )
    if schedule_project_id != project.id:
        raise DomainError(
            "EXECUTION_SCHEDULE_MISMATCH",
            "El cronograma no pertenece a la obra seleccionada.",
            field="schedule_id",
        )
    return project, schedule


def _replace_children(
    session: Session,
    report: DailyReport,
    activities=None,
    costs=None,
) -> None:
    activity_rows = list(activities) if activities is not None else list(report.activities)
    cost_rows = list(costs) if costs is not None else list(report.costs)
    activity_ids = [entry.activity_id for entry in activity_rows]
    if len(activity_ids) != len(set(activity_ids)):
        raise DomainError(
            "EXECUTION_ACTIVITY_DUPLICATE",
            "Cada actividad puede aparecer una sola vez en el parte.",
            field="activities",
        )
    valid_activity_ids = set(
        session.scalars(
            select(ScheduleActivity.id).where(
                ScheduleActivity.schedule_id == report.schedule_id,
                ScheduleActivity.id.in_(activity_ids or [UUID(int=0)]),
            )
        ).all()
    )
    if valid_activity_ids != set(activity_ids):
        raise DomainError(
            "EXECUTION_ACTIVITY_MISMATCH",
            "Una actividad no pertenece al cronograma del parte.",
            field="activities",
        )

    schedule = schedule_repository.get_schedule(session, report.schedule_id)
    budget_item_ids = [entry.budget_item_id for entry in cost_rows]
    valid_budget_items = set(
        session.scalars(
            select(BudgetItem.id)
            .join(BudgetSection, BudgetSection.id == BudgetItem.section_id)
            .where(
                BudgetSection.budget_id == schedule.budget_id,
                BudgetItem.id.in_(budget_item_ids or [UUID(int=0)]),
            )
        ).all()
    )
    if valid_budget_items != set(budget_item_ids):
        raise DomainError(
            "EXECUTION_BUDGET_ITEM_MISMATCH",
            "Una partida no pertenece al presupuesto del cronograma.",
            field="costs",
        )
    if any(cost.activity_id not in valid_activity_ids for cost in cost_rows):
        raise DomainError(
            "EXECUTION_COST_ACTIVITY_MISMATCH",
            "Cada costo debe corresponder a una actividad registrada en el parte.",
            field="costs",
        )

    if activities is not None:
        report.activities.clear()
        session.flush()
        for entry in activity_rows:
            report.activities.append(DailyActivityEntry(**entry.model_dump()))
    if costs is not None:
        report.costs.clear()
        session.flush()
        for cost in cost_rows:
            values = cost.model_dump()
            report.costs.append(
                ExecutionCostEntry(
                    **values,
                    total_cents=item_total(cost.unit_cost_cents, cost.quantity),
                )
            )


def create_report(
    session: Session, data: DailyReportCreate, correlation_id: UUID
) -> DailyReport:
    try:
        _lock_scope(session, data.project_id, data.schedule_id)
        report = DailyReport(
            project_id=data.project_id,
            schedule_id=data.schedule_id,
            report_date=data.report_date,
            responsible=data.responsible,
            weather=data.weather,
            working_hours=data.working_hours,
            general_notes=data.general_notes,
            non_working_reason=data.non_working_reason,
            status="draft",
            row_version=1,
        )
        session.add(report)
        session.flush()
        _replace_children(
            session, report, activities=data.activities, costs=data.costs
        )
        write_audit_event(
            session,
            entity_type="daily_report",
            entity_id=report.id,
            action="create",
            before=None,
            after=_snapshot(report),
            correlation_id=correlation_id,
        )
        session.commit()
        return _require_report(session, report.id)
    except Exception:
        session.rollback()
        raise


def update_report(
    session: Session, report_id: UUID, data: DailyReportUpdate, correlation_id: UUID
) -> DailyReport:
    try:
        preliminary = _require_report(session, report_id)
        _lock_scope(session, preliminary.project_id, preliminary.schedule_id)
        report = _require_report(session, report_id, for_update=True)
        _require_draft(report)
        if report.row_version != data.row_version:
            raise DomainError(
                "VERSION_CONFLICT", "El parte cambió en otra sesión.", status_code=409
            )
        before = _snapshot(report)
        for field in (
            "responsible",
            "weather",
            "working_hours",
            "general_notes",
            "non_working_reason",
        ):
            if field in data.model_fields_set:
                setattr(report, field, getattr(data, field))
        if "activities" in data.model_fields_set or "costs" in data.model_fields_set:
            _replace_children(
                session,
                report,
                activities=data.activities if "activities" in data.model_fields_set else None,
                costs=data.costs if "costs" in data.model_fields_set else None,
            )
        report.row_version += 1
        write_audit_event(
            session,
            entity_type="daily_report",
            entity_id=report.id,
            action="update",
            before=before,
            after=_snapshot(report),
            correlation_id=correlation_id,
        )
        session.commit()
        return _require_report(session, report.id)
    except Exception:
        session.rollback()
        raise


def _calendar_spec(calendar) -> CalendarSpec:
    return CalendarSpec(
        working_weekdays=frozenset(
            weekday.weekday for weekday in calendar.weekdays if weekday.is_working
        ),
        exceptions={item.exception_date: item.is_working for item in calendar.exceptions},
    )


def publish_report(
    session: Session, report_id: UUID, correlation_id: UUID
) -> DailyReport:
    try:
        preliminary = _require_report(session, report_id)
        _lock_scope(session, preliminary.project_id, preliminary.schedule_id)
        report = _require_report(session, report_id, for_update=True)
        _require_draft(report)
        if not report.activities:
            raise DomainError(
                "DAILY_REPORT_EMPTY",
                "Agrega al menos una actividad antes de publicar.",
                field="activities",
            )
        schedule = schedule_repository.get_schedule(session, report.schedule_id)
        calendar = schedule_repository.get_calendar(session, schedule.work_calendar_id)
        has_work = any(
            entry.entry_status != "not_worked"
            and (entry.quantity_today > 0 or entry.work_hours > 0)
            for entry in report.activities
        )
        if has_work and not is_working_day(report.report_date, _calendar_spec(calendar)):
            if not (report.non_working_reason and report.non_working_reason.strip()):
                raise DomainError(
                    "NON_WORKING_REASON_REQUIRED",
                    "Explica por qué se trabajó fuera del calendario.",
                    field="non_working_reason",
                )
        original = None
        if report.corrects_report_id is not None:
            original = _require_report(session, report.corrects_report_id, for_update=True)
            if original.status != "published":
                raise DomainError(
                    "DAILY_REPORT_CORRECTION_INVALID",
                    "El parte original ya no está vigente.",
                    status_code=409,
                )
            original.status = "corrected"
            original.row_version += 1
            # Release the partial unique slot before publishing its replacement.
            session.flush([original])
        before = _snapshot(report)
        report.status = "published"
        report.published_at = datetime.now(timezone.utc)
        report.row_version += 1
        session.flush()
        write_audit_event(
            session,
            entity_type="daily_report",
            entity_id=report.id,
            action="publish",
            before=before,
            after=_snapshot(report),
            correlation_id=correlation_id,
            reason=report.correction_reason,
        )
        session.commit()
        return _require_report(session, report.id)
    except Exception:
        session.rollback()
        raise


def create_correction(
    session: Session, report_id: UUID, reason: str, correlation_id: UUID
) -> DailyReport:
    try:
        original_preliminary = _require_report(session, report_id)
        _lock_scope(
            session,
            original_preliminary.project_id,
            original_preliminary.schedule_id,
        )
        original = _require_report(session, report_id, for_update=True)
        if original.status != "published":
            raise DomainError(
                "DAILY_REPORT_CORRECTION_INVALID",
                "Solo se corrige el parte publicado vigente.",
                status_code=409,
            )
        correction = DailyReport(
            project_id=original.project_id,
            schedule_id=original.schedule_id,
            report_date=original.report_date,
            responsible=original.responsible,
            weather=original.weather,
            working_hours=original.working_hours,
            general_notes=original.general_notes,
            non_working_reason=original.non_working_reason,
            status="draft",
            corrects_report_id=original.id,
            correction_reason=reason.strip(),
            row_version=1,
        )
        session.add(correction)
        session.flush()
        for entry in original.activities:
            correction.activities.append(
                DailyActivityEntry(
                    activity_id=entry.activity_id,
                    entry_status=entry.entry_status,
                    quantity_today=entry.quantity_today,
                    work_hours=entry.work_hours,
                    crew_size=entry.crew_size,
                    remaining_duration_days=entry.remaining_duration_days,
                    notes=entry.notes,
                )
            )
        for cost in original.costs:
            correction.costs.append(
                ExecutionCostEntry(
                    activity_id=cost.activity_id,
                    budget_item_id=cost.budget_item_id,
                    category=cost.category,
                    description=cost.description,
                    quantity=cost.quantity,
                    unit_cost_cents=cost.unit_cost_cents,
                    total_cents=cost.total_cents,
                    reference=cost.reference,
                )
            )
        write_audit_event(
            session,
            entity_type="daily_report",
            entity_id=correction.id,
            action="correct",
            before=_snapshot(original),
            after=_snapshot(correction),
            correlation_id=correlation_id,
            reason=reason,
        )
        session.commit()
        return _require_report(session, correction.id)
    except Exception:
        session.rollback()
        raise


def delete_report(session: Session, report_id: UUID, correlation_id: UUID) -> None:
    try:
        preliminary = _require_report(session, report_id)
        _lock_scope(session, preliminary.project_id, preliminary.schedule_id)
        report = _require_report(session, report_id, for_update=True)
        _require_draft(report)
        before = _snapshot(report)
        session.delete(report)
        write_audit_event(
            session,
            entity_type="daily_report",
            entity_id=report.id,
            action="delete",
            before=before,
            after=None,
            correlation_id=correlation_id,
        )
        session.commit()
    except Exception:
        session.rollback()
        raise


def actual_states(session: Session, schedule_id: UUID, status_date):
    schedule = schedule_repository.get_schedule(session, schedule_id)
    if schedule is None:
        raise DomainError("SCHEDULE_NOT_FOUND", "Cronograma no encontrado.", status_code=404)
    activities = schedule_repository.list_activities(session, schedule_id)
    reports = repository.published_reports_through(session, schedule_id, status_date)
    return activity_actual_states((activity.id for activity in activities), reports)
