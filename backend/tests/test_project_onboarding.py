from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select

from app.budgets.models import Budget
from app.clients.models import Client
from app.projects import service as project_service
from app.projects.models import Project
from app.projects.schemas import ProjectOnboardingCreate
from app.schedules.models import WorkCalendar
from app.templates import service as template_service


@pytest.fixture
def foundation_catalog(client, session) -> dict:
    template_service.seed_project_templates(session)
    created_client = client.post(
        "/api/v1/clients",
        json={"name": "María Vega", "client_type": "person"},
    ).json()
    project_type = next(
        item
        for item in client.get("/api/v1/project-types").json()
        if item["key"] == "vivienda"
    )
    paccha = client.get("/api/v1/locations/default").json()
    template = next(
        item
        for item in client.get(
            "/api/v1/project-templates",
            params={"project_type_id": project_type["id"]},
        ).json()
        if item["key"] == "vivienda_basica"
    )
    return {
        "name": "Casa Paccha",
        "description": "Vivienda unifamiliar",
        "client_id": created_client["id"],
        "new_client": None,
        "responsible_name": "Arq. Jostin",
        "project_type_id": project_type["id"],
        "parish_id": paccha["id"],
        "address": "Paccha, Cuenca",
        "approx_area": "120.000000",
        "floor_count": 1,
        "tentative_start_date": "2026-09-01",
        "base_date": "2026-08-09",
        "template_id": template["id"],
    }


def test_onboarding_creates_project_calendar_and_empty_template_budget(
    client, foundation_catalog
):
    response = client.post("/api/v1/projects/onboard", json=foundation_catalog)

    assert response.status_code == 201, response.text
    body = response.json()
    project = body["project"]
    assert project["parish"] == "Paccha"
    assert project["client"]["name"] == "María Vega"
    assert project["project_type"]["key"] == "vivienda"
    assert project["needs_profile_completion"] is False
    assert body["default_calendar_id"]
    assert body["applied_template_id"] == foundation_catalog["template_id"]

    budget = client.get(f"/api/v1/budgets/{body['initial_budget_id']}").json()
    assert budget["status"] == "draft"
    assert budget["total_cents"] == 0
    assert budget["sections"]
    assert all(not section["items"] for section in budget["sections"])

    calendars = client.get(
        "/api/v1/work-calendars", params={"project_id": project["id"]}
    ).json()
    assert len(calendars) == 1
    assert calendars[0]["timezone"] == "America/Guayaquil"
    assert calendars[0]["hours_per_day"] == "8.000000"
    assert [day["weekday"] for day in calendars[0]["weekdays"] if day["is_working"]] == [
        0,
        1,
        2,
        3,
        4,
        5,
    ]


def test_onboarding_can_create_reusable_client_inline(client, foundation_catalog):
    payload = {
        **foundation_catalog,
        "name": "Casa con cliente nuevo",
        "client_id": None,
        "new_client": {
            "name": "Constructora del Austro",
            "client_type": "company",
            "identification": "0199999999001",
        },
    }

    response = client.post("/api/v1/projects/onboard", json=payload)

    assert response.status_code == 201, response.text
    project = response.json()["project"]
    assert project["client"]["name"] == "Constructora del Austro"
    matches = client.get("/api/v1/clients", params={"q": "0199999999001"}).json()
    assert [item["id"] for item in matches] == [project["client"]["id"]]


def test_onboarding_rolls_back_everything_on_template_failure(
    session, foundation_catalog, monkeypatch
):
    payload = {
        **foundation_catalog,
        "client_id": None,
        "new_client": {
            "name": "Cliente que debe revertirse",
            "client_type": "person",
        },
    }
    before = (
        session.scalar(select(func.count(Project.id))),
        session.scalar(select(func.count(Client.id))),
        session.scalar(select(func.count(WorkCalendar.id))),
        session.scalar(select(func.count(Budget.id))),
    )
    monkeypatch.setattr(
        template_service,
        "apply_template",
        Mock(side_effect=RuntimeError("boom")),
    )

    with pytest.raises(RuntimeError, match="boom"):
        project_service.onboard_project(
            session,
            ProjectOnboardingCreate.model_validate(payload),
            uuid4(),
        )

    after = (
        session.scalar(select(func.count(Project.id))),
        session.scalar(select(func.count(Client.id))),
        session.scalar(select(func.count(WorkCalendar.id))),
        session.scalar(select(func.count(Budget.id))),
    )
    assert after == before
    assert session.scalar(
        select(Client.id).where(Client.name == "Cliente que debe revertirse")
    ) is None


def test_onboarding_rejects_template_from_another_project_type(
    client, foundation_catalog
):
    edificio_type = next(
        item
        for item in client.get("/api/v1/project-types").json()
        if item["key"] == "edificio"
    )
    payload = {**foundation_catalog, "project_type_id": edificio_type["id"]}

    response = client.post("/api/v1/projects/onboard", json=payload)

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "TEMPLATE_PROJECT_TYPE_MISMATCH"


def test_legacy_project_without_professional_profile_remains_readable(client):
    cuenca = client.get(
        "/api/v1/locations/cantons", params={"province": "Azuay"}
    ).json()[0]
    response = client.post(
        "/api/v1/projects",
        json={
            "name": "Proyecto anterior",
            "canton_id": cuenca["id"],
            "base_date": "2026-08-01",
        },
    )

    assert response.status_code == 201, response.text
    body = client.get(f"/api/v1/projects/{response.json()['id']}").json()
    assert body["client"] is None
    assert body["project_type"] is None
    assert body["needs_profile_completion"] is True


@pytest.mark.parametrize(
    ("client_id", "new_client"),
    [
        (None, None),
        (str(UUID(int=1)), {"name": "Cliente duplicado"}),
    ],
)
def test_onboarding_requires_exactly_one_client_source(
    client, foundation_catalog, client_id, new_client
):
    response = client.post(
        "/api/v1/projects/onboard",
        json={
            **foundation_catalog,
            "client_id": client_id,
            "new_client": new_client,
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
