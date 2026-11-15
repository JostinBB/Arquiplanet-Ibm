from datetime import date
from uuid import uuid4

from sqlalchemy import func, select

from app.budgets.models import Budget, BudgetItem, BudgetSection
from app.locations import repository as location_repository
from app.projects.models import Project
from app.projects.schemas import ProjectCreate
from app.projects import service as project_service
from app.templates import service as template_service
from app.templates.models import ProjectTemplate, ProjectTemplateSection, ProjectType


def _seed(session) -> None:
    template_service.seed_project_templates(session)


def test_system_templates_are_seeded_idempotently_and_filtered(client, session):
    _seed(session)
    _seed(session)

    assert session.scalar(select(func.count()).select_from(ProjectType)) == 5
    assert session.scalar(select(func.count()).select_from(ProjectTemplate)) == 4

    project_types = client.get("/api/v1/project-types")
    assert project_types.status_code == 200
    vivienda = next(
        item for item in project_types.json() if item["key"] == "vivienda"
    )

    response = client.get(
        "/api/v1/project-templates",
        params={"project_type_id": vivienda["id"]},
    )

    assert response.status_code == 200
    assert [item["name"] for item in response.json()] == [
        "Vivienda básica",
        "Vivienda de dos plantas",
    ]
    assert all(item["sections"] for item in response.json())


def test_template_sections_reference_normalized_catalog_rows(client, session):
    _seed(session)

    response = client.get("/api/v1/project-templates")

    assert response.status_code == 200
    templates = response.json()
    assert templates
    assert all(
        section["work_classification_id"]
        and section["classification_key"]
        and section["name"]
        for template in templates
        for section in template["sections"]
    )


def test_apply_template_builds_only_empty_draft_structure(session):
    _seed(session)
    project = project_service.create_project(
        session,
        ProjectCreate(
            name="Casa de prueba",
            canton_id=location_repository.cuenca(session).id,
            base_date=date(2026, 8, 9),
        ),
        uuid4(),
    )
    template = session.scalar(
        select(ProjectTemplate).where(ProjectTemplate.key == "vivienda_basica")
    )

    budget = template_service.apply_template(
        session,
        project,
        template,
        date(2026, 8, 9),
        uuid4(),
    )

    assert budget.status == "draft"
    assert budget.direct_total_cents == 0
    assert budget.adjustment_total_cents == 0
    assert budget.total_cents == 0
    assert len(budget.sections) == 7
    assert all(section.items == [] for section in budget.sections)
    assert session.scalar(
        select(func.count())
        .select_from(BudgetItem)
        .join(BudgetSection)
        .where(BudgetSection.budget_id == budget.id)
    ) == 0


def test_template_detail_returns_404_for_unknown_id(client, session):
    _seed(session)

    response = client.get(f"/api/v1/project-templates/{uuid4()}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PROJECT_TEMPLATE_NOT_FOUND"
