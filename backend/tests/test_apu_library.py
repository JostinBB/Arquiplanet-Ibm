from uuid import UUID

from sqlalchemy import func, select

from app.apus.models import ApuComponent, ApuVersion

from tests.test_projects import create_project
from tests.test_resources import add_price, create_resource, create_unit


def create_published_apu(client, *, classification: str = "preliminares", name: str | None = None) -> dict:
    resource_unit = create_unit(client, code=f"resource-{classification}")
    output_unit = create_unit(client, code=f"output-{classification}")
    resource_response = client.post(
        "/api/v1/resources",
        json={
            "name": f"Recurso {classification}",
            "category": "material",
            "unit_id": resource_unit["id"],
        },
    )
    assert resource_response.status_code == 201, resource_response.text
    resource = resource_response.json()
    price = add_price(client, resource["id"], amount_cents=870)
    apu = client.post(
        "/api/v1/apus",
        json={
            "name": name or f"APU {classification}",
            "output_unit_id": output_unit["id"],
            "base_date": "2026-07-31",
            "classification": classification,
        },
    )
    assert apu.status_code == 201, apu.text
    created = apu.json()
    version = created["versions"][0]
    component = client.post(
        f"/api/v1/apus/{created['id']}/versions/{version['id']}/components",
        json={
            "resource_id": resource["id"],
            "resource_price_id": price["id"],
            "input_quantity": "7.200000",
            "waste_rate": "0.050000",
            "row_version": version["row_version"],
        },
    )
    assert component.status_code == 201, component.text
    version = component.json()["versions"][0]
    published = client.post(
        f"/api/v1/apus/{created['id']}/versions/{version['id']}/publish",
        json={"row_version": version["row_version"]},
    )
    assert published.status_code == 200, published.text
    return client.get(f"/api/v1/apus/{created['id']}").json()


def copy_apu(client, source: dict, project: dict) -> dict:
    response = client.post(
        "/api/v1/apus/copy-to-project",
        json={"source_apu_ids": [source["id"]], "target_project_id": project["id"]},
    )
    assert response.status_code == 201, response.text
    return response.json()[0]


def test_copy_only_selected_published_apus(client):
    project = create_project(client)
    first = create_published_apu(client, classification="preliminares")
    second = create_published_apu(client, classification="acabados")

    response = client.post(
        "/api/v1/apus/copy-to-project",
        json={"source_apu_ids": [first["id"]], "target_project_id": project["id"]},
    )

    assert response.status_code == 201, response.text
    copies = response.json()
    assert len(copies) == 1
    assert copies[0]["source_apu_id"] == first["id"]
    assert copies[0]["name"] != second["name"]
    assert copies[0]["scope"] == "project"
    assert copies[0]["project_id"] == project["id"]
    assert copies[0]["versions"][0]["status"] == "draft"


def test_copy_is_independent_from_source(client):
    project = create_project(client)
    source = create_published_apu(client)
    copy = copy_apu(client, source, project)
    source_version = source["versions"][0]
    duplicate = client.post(
        f"/api/v1/apus/{source['id']}/versions/{source_version['id']}/duplicate",
        json={"reason": "Nueva version"},
    )
    assert duplicate.status_code == 201, duplicate.text
    draft = duplicate.json()
    changed = client.patch(
        f"/api/v1/apus/{source['id']}/versions/{draft['id']}",
        json={"other_indirect_cents": 100, "row_version": draft["row_version"]},
    )
    assert changed.status_code == 200, changed.text

    assert client.get(f"/api/v1/apus/{copy['id']}").json()["versions"][0][
        "unit_price_cents"
    ] == copy["versions"][0]["unit_price_cents"]


def test_copy_audits_each_snapshot_with_the_request_correlation_id(client):
    project = create_project(client)
    source = create_published_apu(client)
    correlation_id = "e724e10b-4c04-4e9d-b3d9-22eb0f054179"

    copied = client.post(
        "/api/v1/apus/copy-to-project",
        json={"source_apu_ids": [source["id"]], "target_project_id": project["id"]},
        headers={"x-correlation-id": correlation_id},
    )

    assert copied.status_code == 201, copied.text
    events = client.get("/api/v1/audit", params={"action": "copy"}).json()
    assert {event["entity_type"] for event in events} == {"apu", "apu_version", "apu_component"}
    assert {event["correlation_id"] for event in events} == {correlation_id}


def test_copy_validates_every_source_before_creating_any_project_apus(client):
    project = create_project(client)
    published = create_published_apu(client)
    unit = create_unit(client, code="draft-output")
    draft = client.post(
        "/api/v1/apus",
        json={
            "name": "APU sin publicar",
            "output_unit_id": unit["id"],
            "base_date": "2026-07-31",
            "classification": "acabados",
        },
    ).json()

    response = client.post(
        "/api/v1/apus/copy-to-project",
        json={"source_apu_ids": [published["id"], draft["id"]], "target_project_id": project["id"]},
    )

    assert response.status_code == 409
    assert client.get(
        "/api/v1/apus", params={"scope": "project", "project_id": project["id"]}
    ).json() == []


def test_list_apus_filters_library_and_project_scope(client):
    project = create_project(client)
    general = create_published_apu(client, name="Hormigón de biblioteca")
    project_copy = copy_apu(client, general, project)

    library = client.get(
        "/api/v1/apus",
        params={"scope": "general", "classification": "preliminares", "status": "published", "q": "biblioteca"},
    )
    project_apus = client.get(
        "/api/v1/apus",
        params={"scope": "project", "project_id": project["id"], "status": "draft"},
    )
    by_code = client.get("/api/v1/apus", params={"q": general["code"].lower()})

    assert [apu["id"] for apu in library.json()] == [general["id"]]
    assert [apu["id"] for apu in project_apus.json()] == [project_copy["id"]]
    assert [apu["id"] for apu in by_code.json()] == [general["id"]]


def test_duplicate_marks_parent_apu_as_draft_for_filters_and_audits_transition(client):
    source = create_published_apu(client)
    version = source["versions"][0]

    response = client.post(
        f"/api/v1/apus/{source['id']}/versions/{version['id']}/duplicate",
        json={"reason": "Actualizar costos"},
    )

    assert response.status_code == 201, response.text
    assert response.json()["status"] == "draft"
    detail = client.get(f"/api/v1/apus/{source['id']}").json()
    assert detail["status"] == "draft"
    drafts = client.get("/api/v1/apus", params={"status": "draft"}).json()
    assert [apu["id"] for apu in drafts] == [source["id"]]
    assert source["id"] not in {
        apu["id"] for apu in client.get("/api/v1/apus", params={"status": "published"}).json()
    }
    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "apu", "entity_id": source["id"], "action": "update"},
    ).json()
    assert len(events) == 1
    assert events[0]["before"] == {"status": "published"}
    assert events[0]["after"] == {"status": "draft"}


def test_duplicate_rejects_creating_a_second_draft_for_the_same_apu(client, session):
    source = create_published_apu(client)
    published = source["versions"][0]
    first = client.post(
        f"/api/v1/apus/{source['id']}/versions/{published['id']}/duplicate",
        json={"reason": "Primera revisión"},
    )

    repeated = client.post(
        f"/api/v1/apus/{source['id']}/versions/{published['id']}/duplicate",
        json={"reason": "Segunda revisión"},
    )

    assert first.status_code == 201, first.text
    assert repeated.status_code == 409, repeated.text
    assert repeated.json()["error"]["code"] == "APU_DRAFT_EXISTS"
    assert session.scalar(
        select(func.count()).select_from(ApuVersion).where(
            ApuVersion.apu_id == UUID(source["id"]),
            ApuVersion.status == "draft",
        )
    ) == 1


def test_publishing_one_of_two_legacy_drafts_keeps_parent_status_draft(client, session):
    source = create_published_apu(client)
    published = source["versions"][0]
    first_draft = client.post(
        f"/api/v1/apus/{source['id']}/versions/{published['id']}/duplicate",
        json={"reason": "Borrador existente"},
    ).json()
    first_draft_model = session.get(ApuVersion, UUID(first_draft["id"]))
    legacy_draft = ApuVersion(
        apu_id=first_draft_model.apu_id,
        version_number=first_draft_model.version_number + 1,
        status="draft",
        base_date=first_draft_model.base_date,
        direct_cost_cents=first_draft_model.direct_cost_cents,
        indirect_rate=first_draft_model.indirect_rate,
        other_indirect_cents=first_draft_model.other_indirect_cents,
        unit_price_cents=first_draft_model.unit_price_cents,
        notes=first_draft_model.notes,
    )
    session.add(legacy_draft)
    session.flush()
    for original in first_draft_model.components:
        session.add(ApuComponent(
            apu_version_id=legacy_draft.id,
            resource_id=original.resource_id,
            resource_price_id=original.resource_price_id,
            input_quantity=original.input_quantity,
            consumption_coefficient=original.consumption_coefficient,
            waste_rate=original.waste_rate,
            performance=original.performance,
            sort_order=original.sort_order,
            unit_price_cents=original.unit_price_cents,
            subtotal_cents=original.subtotal_cents,
        ))
    session.commit()

    published_first_draft = client.post(
        f"/api/v1/apus/{source['id']}/versions/{first_draft['id']}/publish",
        json={"row_version": first_draft["row_version"], "reason": "Publicar uno"},
    )

    assert published_first_draft.status_code == 200, published_first_draft.text
    session.expire_all()
    detail = client.get(f"/api/v1/apus/{source['id']}").json()
    assert detail["status"] == "draft"
    assert len([version for version in detail["versions"] if version["status"] == "draft"]) == 1


def test_create_rejects_a_whitespace_only_explicit_code(client):
    unit = create_unit(client, code="blank-code-output")

    response = client.post(
        "/api/v1/apus",
        json={
            "code": "   ",
            "name": "APU inv\u00e1lido",
            "output_unit_id": unit["id"],
            "base_date": "2026-07-31",
            "classification": "preliminares",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["field"] == "code"
