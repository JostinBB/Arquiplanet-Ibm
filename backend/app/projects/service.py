from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.audit import write_audit_event
from app.core.errors import DomainError
from app.projects import repository
from app.projects.models import Project, Unit
from app.projects.schemas import ProjectCreate, ProjectRead, ProjectUpdate, UnitCreate, UnitRead
from app.locations.repository import validate_location
from app.core.codes import internal_code, next_number, reconcile_code
from app.inventory.models import InventoryDocument, WarehouseProject
from app.execution.models import DailyReport
from app.budgets.models import Budget
from app.schedules import repository as schedule_repository
from app.schedules.models import (
    Schedule,
    ScheduleActivity,
    ScheduleBaseline,
    ScheduleProgressEntry,
    WeeklyPlan,
    WorkCalendar,
)


def _project_snapshot(project: Project) -> dict:
    return ProjectRead.model_validate(project).model_dump(mode="json")


def create_project(session: Session, data: ProjectCreate, correlation_id: UUID) -> Project:
    if data.code and repository.get_project_by_code(session, data.code):
        raise DomainError(
            "PROJECT_CODE_EXISTS",
            "Ya existe un proyecto con ese código.",
            status_code=409,
            field="code",
        )
    validate_location(session, data.canton_id, data.parish_id)
    display_number = next_number(session, "project")
    code = data.code or internal_code("PRJ", display_number)
    if data.code:
        reconcile_code(session, "project", "PRJ", data.code)
    payload = data.model_dump(exclude={"code"})
    project = Project(code=code, display_number=display_number, **payload)
    session.add(project)
    session.flush()
    write_audit_event(
        session,
        entity_type="project",
        entity_id=project.id,
        action="create",
        before=None,
        after=_project_snapshot(project),
        correlation_id=correlation_id,
    )
    session.commit()
    return project


def require_project(
    session: Session,
    project_id: UUID,
    *,
    include_archived: bool = False,
    for_update: bool = False,
) -> Project:
    project = repository.get_project(
        session,
        project_id,
        include_archived=include_archived,
        for_update=for_update,
    )
    if not project:
        raise DomainError("PROJECT_NOT_FOUND", "Proyecto no encontrado.", status_code=404)
    return project


def update_project(
    session: Session,
    project_id: UUID,
    data: ProjectUpdate,
    correlation_id: UUID,
) -> Project:
    project = require_project(session, project_id)
    before = _project_snapshot(project)
    updates = data.model_dump(exclude_unset=True)
    next_canton_id = updates.get("canton_id", project.canton_id)
    next_parish_id = updates.get("parish_id", project.parish_id)
    validate_location(session, next_canton_id, next_parish_id)
    if code := updates.get("code"):
        existing = repository.get_project_by_code(session, code)
        if existing and existing.id != project.id:
            raise DomainError(
                "PROJECT_CODE_EXISTS",
                "Ya existe un proyecto con ese código.",
                status_code=409,
                field="code",
            )
    for field, value in updates.items():
        setattr(project, field, value)
    session.flush()
    write_audit_event(
        session,
        entity_type="project",
        entity_id=project.id,
        action="update",
        before=before,
        after=_project_snapshot(project),
        correlation_id=correlation_id,
    )
    session.commit()
    return project


def archive_project(session: Session, project_id: UUID, correlation_id: UUID) -> Project:
    project = require_project(session, project_id, for_update=True)
    before = _project_snapshot(project)
    archived_at = datetime.now(timezone.utc)
    project.archived_at = archived_at
    session.execute(
        update(Schedule)
        .where(
            Schedule.budget_id.in_(
                select(Budget.id).where(Budget.project_id == project_id)
            )
        )
        .values(status="archived", archived_at=archived_at)
    )
    session.execute(
        update(WorkCalendar)
        .where(WorkCalendar.project_id == project_id)
        .values(archived_at=archived_at)
    )
    session.flush()
    write_audit_event(
        session,
        entity_type="project",
        entity_id=project.id,
        action="archive",
        before=before,
        after=_project_snapshot(project),
        correlation_id=correlation_id,
    )
    session.commit()
    return project


def delete_project(session: Session, project_id: UUID, correlation_id: UUID) -> None:
    project = require_project(
        session,
        project_id,
        include_archived=True,
        for_update=True,
    )
    before = _project_snapshot(project)
    locked_schedules = schedule_repository.list_schedules(
        session,
        project_id=project_id,
        include_archived=True,
        for_update=True,
    )
    schedule_ids = [schedule.id for schedule in locked_schedules]
    if schedule_ids:
        official_execution = session.scalar(
            select(DailyReport.id)
            .where(
                DailyReport.schedule_id.in_(schedule_ids),
                DailyReport.status.in_(("published", "corrected")),
            )
            .limit(1)
        )
        if official_execution:
            raise DomainError(
                "PROJECT_HAS_OFFICIAL_EXECUTION",
                "La obra tiene partes diarios publicados; archívala en lugar de eliminarla.",
                status_code=409,
            )
        official_baseline = session.scalar(
            select(ScheduleBaseline.id)
            .where(ScheduleBaseline.schedule_id.in_(schedule_ids))
            .limit(1)
        )
        official_progress = session.scalar(
            select(ScheduleProgressEntry.id)
            .join(
                ScheduleActivity,
                ScheduleActivity.id == ScheduleProgressEntry.activity_id,
            )
            .where(ScheduleActivity.schedule_id.in_(schedule_ids))
            .limit(1)
        )
        locked_plan = session.scalar(
            select(WeeklyPlan.id)
            .where(
                WeeklyPlan.schedule_id.in_(schedule_ids),
                WeeklyPlan.status == "locked",
            )
            .limit(1)
        )
        if official_baseline or official_progress or locked_plan:
            raise DomainError(
                "PROJECT_HAS_OFFICIAL_SCHEDULE",
                "El proyecto tiene planificación oficial; archívelo en lugar de eliminarlo.",
                status_code=409,
            )
    session.execute(
        delete(DailyReport).where(
            DailyReport.project_id == project_id,
            DailyReport.status == "draft",
        )
    )
    session.execute(
        delete(InventoryDocument).where(
            InventoryDocument.project_id == project_id,
            InventoryDocument.status == "draft",
        )
    )
    session.execute(
        delete(WarehouseProject).where(WarehouseProject.project_id == project_id)
    )
    session.execute(
        update(InventoryDocument)
        .where(
            InventoryDocument.project_id == project_id,
            InventoryDocument.status.in_(("posted", "reversed")),
        )
        .values(project_id=None)
    )
    session.delete(project)
    session.flush()
    write_audit_event(
        session,
        entity_type="project",
        entity_id=project_id,
        action="delete",
        before=before,
        after=None,
        correlation_id=correlation_id,
    )
    session.commit()


def create_unit(session: Session, data: UnitCreate, correlation_id: UUID) -> Unit:
    if repository.get_unit_by_code(session, data.code):
        raise DomainError("UNIT_CODE_EXISTS", "Ya existe esa unidad.", status_code=409, field="code")
    unit = Unit(**data.model_dump())
    session.add(unit)
    session.flush()
    write_audit_event(
        session,
        entity_type="unit",
        entity_id=unit.id,
        action="create",
        before=None,
        after=UnitRead.model_validate(unit).model_dump(mode="json"),
        correlation_id=correlation_id,
    )
    session.commit()
    return unit
