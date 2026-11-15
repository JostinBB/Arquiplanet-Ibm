from uuid import UUID

from sqlalchemy import func, select

from app.apus.models import Apu, ApuComponent, ApuVersion
from app.budgets.models import Budget, BudgetItem, BudgetSection
from app.projects.models import Project
from app.resources.models import Resource, ResourcePrice
from tests.test_apu_library import copy_apu, create_published_apu
from tests.test_projects import create_project


def test_delete_project_cascades_owned_graph_and_preserves_shared_catalog(client, session):
    project = create_project(client)
    source = create_published_apu(client, name="Plantilla general conservada")
    source_component = source["versions"][0]["components"][0]
    copied = copy_apu(client, source, project)
    copied_version = copied["versions"][0]
    published_copy = client.post(
        f"/api/v1/apus/{copied['id']}/versions/{copied_version['id']}/publish",
        json={"row_version": copied_version["row_version"]},
    )
    assert published_copy.status_code == 200, published_copy.text

    budget = client.post(
        "/api/v1/budgets",
        json={"project_id": project["id"], "name": "Presupuesto del proyecto", "base_date": "2026-08-02"},
    ).json()
    budget = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={"classification": "preliminares", "row_version": budget["row_version"]},
    ).json()
    section = budget["sections"][0]
    item = client.post(
        f"/api/v1/budgets/{budget['id']}/sections/{section['id']}/items",
        json={
            "code": "PRE-0001",
            "description": "Rubro ligado al APU del proyecto",
            "quantity": "1.000000",
            "apu_version_id": published_copy.json()["id"],
            "row_version": budget["row_version"],
        },
    )
    assert item.status_code == 201, item.text

    deleted = client.delete(f"/api/v1/projects/{project['id']}")

    assert deleted.status_code == 204, deleted.text
    project_id = UUID(project["id"])
    assert session.get(Project, project_id) is None
    assert session.scalar(select(func.count()).select_from(Budget).where(Budget.project_id == project_id)) == 0
    assert session.scalar(select(func.count()).select_from(Apu).where(Apu.project_id == project_id)) == 0
    assert session.scalar(select(func.count()).select_from(BudgetSection)) == 0
    assert session.scalar(select(func.count()).select_from(BudgetItem)) == 0
    assert session.scalar(select(func.count()).select_from(ApuVersion).where(ApuVersion.apu_id == UUID(copied["id"]))) == 0
    assert session.scalar(select(func.count()).select_from(ApuComponent).where(ApuComponent.apu_version_id == UUID(copied_version["id"]))) == 0

    assert session.get(Apu, UUID(source["id"])) is not None
    assert session.get(Resource, UUID(source_component["resource_id"])) is not None
    assert session.get(ResourcePrice, UUID(source_component["resource_price_id"])) is not None


def test_delete_unknown_project_returns_not_found(client):
    response = client.delete("/api/v1/projects/00000000-0000-0000-0000-000000000999")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "PROJECT_NOT_FOUND"
