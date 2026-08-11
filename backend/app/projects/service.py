from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.audit import write_audit_event
from app.core.errors import DomainError
from app.projects import repository
from app.projects.models import Project, Unit
from app.projects.schemas import (
    ProjectCreate,
    ProjectOnboardingCreate,
    ProjectOnboardingRead,
    ProjectRead,
    ProjectUpdate,
    UnitCreate,
    UnitRead,
)
from app.locations.repository import validate_location
from app.locations.models import Parish
from app.core.codes import internal_code, next_number, reconcile_code
from app.clients import service as client_service
from app.schedules import service as schedule_service
from app.schedules.schemas import WorkCalendarCreate
from app.templates import service as template_service
from app.inventory.models import InventoryDocument, WarehouseProject
from app.documents import lifecycle as document_lifecycle
from app.documents.storage import DocumentStorage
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


def build_project(
    session: Session,
    data: ProjectCreate,
    correlation_id: UUID,
) -> Project:
    if data.code and repository.get_project_by_code(session, data.code):
        raise DomainError(
            "PROJECT_CODE_EXISTS",
            "Ya existe un proyecto con ese código.",
            status_code=409,
            field="code",
        )
    validate_location(session, data.canton_id, data.parish_id)
    if data.client_id is not None:
        client_service.require_client(session, data.client_id)
    if data.project_type_id is not None:
        template_service.require_project_type(session, data.project_type_id)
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
    return project


def create_project(session: Session, data: ProjectCreate, correlation_id: UUID) -> Project:
    try:
        project = build_project(session, data, correlation_id)
        session.commit()
        return project
    except Exception:
        session.rollback()
        raise


def onboard_project(
    session: Session,
    data: ProjectOnboardingCreate,
    correlation_id: UUID,
) -> ProjectOnboardingRead:
    """Create the complete project foundation in one database transaction."""
    try:
        client = (
            client_service.require_client(session, data.client_id)
            if data.client_id is not None
            else client_service.build_client(session, data.new_client, correlation_id)
        )
        project_type = template_service.require_project_type(
            session, data.project_type_id
        )
        parish = session.get(Parish, data.parish_id)
        if parish is None:
            raise DomainError(
                "PARISH_NOT_FOUND",
                "Selecciona una parroquia válida.",
                field="parish_id",
            )
        validate_location(session, parish.canton_id, parish.id)
        template = (
            template_service.require_template(session, data.template_id)
            if data.template_id is not None
            else None
        )
        if template is not None and template.project_type_id != project_type.id:
            raise DomainError(
                "TEMPLATE_PROJECT_TYPE_MISMATCH",
                "La plantilla no corresponde al tipo de proyecto seleccionado.",
                field="template_id",
            )

        project = build_project(
            session,
            ProjectCreate(
                name=data.name,
                description=data.description,
                client_id=client.id,
                responsible_name=data.responsible_name,
                project_type_id=project_type.id,
                parish_id=parish.id,
                canton_id=parish.canton_id,
                address=data.address,
                approx_area=data.approx_area,
                floor_count=data.floor_count,
                tentative_start_date=data.tentative_start_date,
                base_date=data.base_date,
                currency="USD",
                default_indirect_rate=Decimal("0"),
                default_tax_rate=Decimal("0.13"),
            ),
            correlation_id,
        )
        calendar = schedule_service.build_calendar(
            session,
            WorkCalendarCreate(
                project_id=project.id,
                name="Calendario de obra",
                hours_per_day=Decimal("8.000000"),
                timezone="America/Guayaquil",
                working_weekdays=[0, 1, 2, 3, 4, 5],
                is_default=True,
            ),
            correlation_id,
        )
        budget = (
            template_service.apply_template(
                session,
                project,
                template,
                data.base_date,
                correlation_id,
            )
            if template is not None
            else None
        )
        session.commit()
        return ProjectOnboardingRead(
            project=ProjectRead.model_validate(project),
            default_calendar_id=calendar.id,
            initial_budget_id=budget.id if budget is not None else None,
            applied_template_id=template.id if template is not None else None,
        )
    except Exception:
        session.rollback()
        raise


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


def _delete_project_data(session: Session, project_id: UUID, correlation_id: UUID) -> None:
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
    document_lifecycle.delete_project_document_catalog(session, project_id)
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


def delete_project(
    session: Session,
    storage: DocumentStorage,
    project_id: UUID,
    correlation_id: UUID,
) -> None:
    require_project(
        session,
        project_id,
        include_archived=True,
        for_update=True,
    )
    prepared = document_lifecycle.prepare_project_deletion(
        session,
        storage,
        project_id,
    )
    try:
        _delete_project_data(session, project_id, correlation_id)
    except Exception:
        session.rollback()
        document_lifecycle.restore_project_deletion(storage, prepared)
        raise
    document_lifecycle.finalize_project_deletion(storage, prepared)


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
