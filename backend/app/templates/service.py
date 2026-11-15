from datetime import date
from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.budgets.models import Budget, BudgetSection
from app.core.audit import write_audit_event
from app.core.catalog_models import WorkClassification
from app.core.catalogs import WORK_CLASSIFICATIONS
from app.core.codes import internal_code, next_number
from app.core.errors import DomainError
from app.projects.models import Project
from app.templates import repository
from app.templates.models import ProjectTemplate, ProjectTemplateSection, ProjectType


PROJECT_TYPES = (
    ("vivienda", "Vivienda"),
    ("edificio", "Edificio"),
    ("remodelacion", "Remodelación"),
    ("ampliacion", "Ampliación"),
    ("otro", "Otro"),
)

TEMPLATE_DEFINITIONS = (
    (
        "vivienda_basica",
        "Vivienda básica",
        "Estructura inicial para una vivienda unifamiliar.",
        "vivienda",
        (
            "preliminares",
            "cimentacion",
            "mamposteria",
            "acabados",
            "hidrosanitarias",
            "electrico",
            "exteriores",
        ),
    ),
    (
        "vivienda_dos_plantas",
        "Vivienda de dos plantas",
        "Estructura inicial para una vivienda de dos plantas.",
        "vivienda",
        (
            "preliminares",
            "cimentacion",
            "estructura_metalica",
            "mamposteria",
            "acabados",
            "hidrosanitarias",
            "electrico",
            "exteriores",
        ),
    ),
    (
        "remodelacion",
        "Remodelación",
        "Estructura inicial para trabajos de remodelación.",
        "remodelacion",
        (
            "preliminares",
            "mamposteria",
            "acabados",
            "hidrosanitarias",
            "electrico",
        ),
    ),
    (
        "edificio_pequeno",
        "Edificio pequeño",
        "Estructura inicial para un edificio de escala pequeña.",
        "edificio",
        (
            "preliminares",
            "cimentacion",
            "estructura_metalica",
            "mamposteria",
            "acabados",
            "hidrosanitarias",
            "electrico",
            "exteriores",
        ),
    ),
)


def _catalog_id(path: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"arquiplanet:{path.casefold()}")


def seed_project_templates(session: Session) -> None:
    """Install the versioned system project types and structure-only templates."""
    classification_by_key = {
        row.key: row
        for row in session.scalars(select(WorkClassification)).all()
    }
    missing = set(WORK_CLASSIFICATIONS).difference(classification_by_key)
    if missing:
        raise RuntimeError(
            "Missing seeded work classifications: " + ", ".join(sorted(missing))
        )

    project_type_by_key = {
        row.key: row for row in session.scalars(select(ProjectType)).all()
    }
    for sort_order, (key, name) in enumerate(PROJECT_TYPES, start=1):
        project_type = project_type_by_key.get(key)
        if project_type is None:
            project_type = ProjectType(
                id=_catalog_id(f"project-type:{key}"),
                key=key,
                name=name,
                sort_order=sort_order,
                is_active=True,
            )
            session.add(project_type)
            project_type_by_key[key] = project_type
        else:
            project_type.name = name
            project_type.sort_order = sort_order
            project_type.is_active = True
    session.flush()

    template_by_key = {
        row.key: row for row in session.scalars(select(ProjectTemplate)).all()
    }
    for key, name, description, project_type_key, classifications in TEMPLATE_DEFINITIONS:
        template = template_by_key.get(key)
        if template is None:
            template = ProjectTemplate(
                id=_catalog_id(f"project-template:{key}"),
                key=key,
                name=name,
                description=description,
                project_type_id=project_type_by_key[project_type_key].id,
                is_system=True,
                is_active=True,
            )
            session.add(template)
            session.flush()
            template_by_key[key] = template
        else:
            template.name = name
            template.description = description
            template.project_type_id = project_type_by_key[project_type_key].id
            template.is_system = True
            template.is_active = True

        existing_classification_ids = {
            row.work_classification_id
            for row in session.scalars(
                select(ProjectTemplateSection).where(
                    ProjectTemplateSection.template_id == template.id
                )
            ).all()
        }
        for sort_order, classification_key in enumerate(classifications, start=1):
            classification = classification_by_key[classification_key]
            if classification.id in existing_classification_ids:
                section = session.scalar(
                    select(ProjectTemplateSection).where(
                        ProjectTemplateSection.template_id == template.id,
                        ProjectTemplateSection.work_classification_id
                        == classification.id,
                    )
                )
                section.sort_order = sort_order
                continue
            session.add(
                ProjectTemplateSection(
                    id=_catalog_id(
                        f"project-template-section:{key}:{classification_key}"
                    ),
                    template_id=template.id,
                    work_classification_id=classification.id,
                    name_override=None,
                    sort_order=sort_order,
                )
            )
    session.commit()


def require_project_type(session: Session, project_type_id: UUID) -> ProjectType:
    project_type = repository.get_project_type(session, project_type_id)
    if project_type is None:
        raise DomainError(
            "PROJECT_TYPE_NOT_FOUND",
            "No se encontró el tipo de proyecto.",
            status_code=404,
        )
    return project_type


def require_template(session: Session, template_id: UUID) -> ProjectTemplate:
    template = repository.get_template(session, template_id)
    if template is None:
        raise DomainError(
            "PROJECT_TEMPLATE_NOT_FOUND",
            "No se encontró la plantilla del proyecto.",
            status_code=404,
        )
    return template


def list_templates(
    session: Session,
    *,
    project_type_id: UUID | None = None,
) -> list[ProjectTemplate]:
    if project_type_id is not None:
        require_project_type(session, project_type_id)
    return repository.list_templates(session, project_type_id=project_type_id)


def apply_template(
    session: Session,
    project: Project,
    template: ProjectTemplate,
    base_date: date,
    correlation_id: UUID,
) -> Budget:
    """Build an empty draft budget without committing the caller's transaction."""
    if project.archived_at is not None:
        raise DomainError(
            "PROJECT_NOT_FOUND",
            "No se encontró el proyecto.",
            status_code=404,
        )
    display_number = next_number(session, f"budget:{project.id}")
    budget = Budget(
        project_id=project.id,
        display_number=display_number,
        code=internal_code("PRES", display_number),
        name=f"Presupuesto inicial · {template.name}",
        revision_number=1,
        base_date=base_date,
        status="draft",
        direct_total_cents=0,
        adjustment_total_cents=0,
        total_cents=0,
        row_version=1,
    )
    for template_section in template.sections:
        classification = template_section.classification_ref
        budget.sections.append(
            BudgetSection(
                code=WORK_CLASSIFICATIONS[classification.key][1],
                name=template_section.name,
                classification=classification.key,
                work_classification_id=classification.id,
                sort_order=template_section.sort_order,
            )
        )
    session.add(budget)
    session.flush()
    write_audit_event(
        session,
        entity_type="budget",
        entity_id=budget.id,
        action="create",
        before=None,
        after={
            "status": budget.status,
            "revision_number": budget.revision_number,
            "direct_total_cents": 0,
            "adjustment_total_cents": 0,
            "total_cents": 0,
            "row_version": 1,
            "template_id": str(template.id),
        },
        correlation_id=correlation_id,
        reason="Plantilla inicial aplicada",
    )
    return budget
