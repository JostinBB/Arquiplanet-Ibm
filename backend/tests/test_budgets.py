from tests.test_apus import create_apu_with_component, create_draft_with_component
from tests.test_apu_library import copy_apu, create_published_apu as create_library_apu
from tests.test_projects import create_project
from app.budgets.models import BudgetSection
from uuid import UUID


def create_published_apu(client, *, direct: int = 6577, indirect_rate: str = "0.000000") -> dict:
    if direct == 6577 and indirect_rate == "0.000000":
        apu, _, _ = create_apu_with_component(client)
        version = apu["versions"][0]
    else:
        version = create_draft_with_component(client, amount_cents=direct, quantity="1.000000")
    if indirect_rate != "0.000000":
        response = client.patch(
            f"/api/v1/apus/{version['apu_id']}/versions/{version['id']}",
            json={"indirect_rate": indirect_rate, "row_version": version["row_version"]},
        )
        assert response.status_code == 200, response.text
        version = response.json()
    response = client.post(
        f"/api/v1/apus/{version['apu_id']}/versions/{version['id']}/publish",
        json={"row_version": version["row_version"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def create_budget_with_item(client) -> tuple[dict, dict]:
    project = create_project(client)
    apu_version = create_published_apu(client)
    response = client.post(
        "/api/v1/budgets",
        json={
            "project_id": project["id"],
            "code": "PRES-001",
            "name": "Presupuesto Casa Bellavista",
            "base_date": "2026-07-31",
        },
    )
    assert response.status_code == 201, response.text
    budget = response.json()

    section_response = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={
            "classification": "cimentacion",
            "row_version": budget["row_version"],
        },
    )
    assert section_response.status_code == 201, section_response.text
    budget = section_response.json()
    section = budget["sections"][0]

    item_response = client.post(
        f"/api/v1/budgets/{budget['id']}/sections/{section['id']}/items",
        json={
            "code": "01.001",
            "description": "Hormigón simple",
            "quantity": "2.500000",
            "apu_version_id": apu_version["id"],
            "sort_order": 1,
            "row_version": budget["row_version"],
        },
    )
    assert item_response.status_code == 201, item_response.text
    return item_response.json(), apu_version


def create_draft_budget(client, *, code: str = "PRES-CLAS") -> dict:
    project = create_project(client)
    response = client.post(
        "/api/v1/budgets",
        json={
            "project_id": project["id"],
            "code": code,
            "name": "Presupuesto clasificado",
            "base_date": "2026-07-31",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_section_requires_official_classification_and_derives_catalog_values(client):
    budget = create_draft_budget(client)
    invalid = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={"classification": "obra_gris", "row_version": budget["row_version"]},
    )
    assert invalid.status_code == 422

    noncanonical_code = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={
            "classification": "cimentacion",
            "code": "XLS-01",
            "row_version": budget["row_version"],
        },
    )
    assert noncanonical_code.status_code == 422

    created = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={"classification": "cimentacion", "row_version": budget["row_version"]},
    )
    assert created.status_code == 201, created.text
    section = created.json()["sections"][0]
    assert section["classification"] == "cimentacion"
    assert section["code"] == "CIM"
    assert section["name"] == "CIMENTACI\u00d3N"
    assert section["sort_order"] == 4


def test_section_persists_normalized_work_classification(client, session):
    budget = create_draft_budget(client, code="PRES-NORMALIZED")

    created = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={"classification": "cimentacion", "row_version": budget["row_version"]},
    )

    assert created.status_code == 201, created.text
    stored = session.get(BudgetSection, UUID(created.json()["sections"][0]["id"]))
    assert stored.work_classification_id is not None


def test_budget_item_freezes_complete_apu_price(client):
    published = create_published_apu(client, direct=1000, indirect_rate="0.150000")
    budget = create_draft_budget(client, code="PRES-PRICE")
    section = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={"classification": "cimentacion", "row_version": budget["row_version"]},
    ).json()
    item_response = client.post(
        f"/api/v1/budgets/{budget['id']}/sections/{section['sections'][0]['id']}/items",
        json={
            "code": "CIM-0001",
            "description": "APU con precio completo",
            "quantity": "2.000000",
            "apu_version_id": published["id"],
            "row_version": section["row_version"],
        },
    )
    assert item_response.status_code == 201, item_response.text
    item = item_response.json()["sections"][0]["items"][0]
    assert item["unit_price_cents"] == 1150
    assert item["subtotal_cents"] == 2300


def test_budget_calculates_items_and_adjustments_exactly(client):
    budget, _ = create_budget_with_item(client)
    assert budget["direct_total_cents"] == 16443
    assert budget["sections"][0]["items"][0]["unit_price_cents"] == 6577
    assert budget["sections"][0]["items"][0]["subtotal_cents"] == 16443

    adjustment_response = client.post(
        f"/api/v1/budgets/{budget['id']}/adjustments",
        json={
            "name": "Costos indirectos",
            "kind": "percentage",
            "rate": "0.120000",
            "base": "direct",
            "sort_order": 1,
            "row_version": budget["row_version"],
        },
    )
    assert adjustment_response.status_code == 201, adjustment_response.text
    adjusted = adjustment_response.json()
    assert adjusted["adjustments"][0]["amount_cents"] == 1973
    assert adjusted["adjustment_total_cents"] == 1973
    assert adjusted["total_cents"] == 18416


def test_budget_requires_published_apu_version(client):
    project = create_project(client)
    draft_version = create_draft_with_component(client, amount_cents=6577, quantity="1.000000")
    budget = client.post(
        "/api/v1/budgets",
        json={
            "project_id": project["id"],
            "code": "PRES-DRAFT",
            "name": "Presupuesto borrador",
            "base_date": "2026-07-31",
        },
    ).json()
    budget = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={
            "classification": "cimentacion",
            "row_version": budget["row_version"],
        },
    ).json()
    section = budget["sections"][0]

    response = client.post(
        f"/api/v1/budgets/{budget['id']}/sections/{section['id']}/items",
        json={
            "code": "01.001",
            "description": "APU no publicado",
            "quantity": "1.000000",
            "apu_version_id": draft_version["id"],
            "row_version": budget["row_version"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "APU_VERSION_NOT_PUBLISHED"


def test_budget_rejects_project_apu_from_a_different_project(client):
    source_project = create_project(client, code="PRJ-SOURCE")
    target_project = create_project(client, code="PRJ-TARGET")
    source = create_library_apu(client, classification="cimentacion")
    project_apu = copy_apu(client, source, source_project)
    project_version = project_apu["versions"][0]
    published = client.post(
        f"/api/v1/apus/{project_apu['id']}/versions/{project_version['id']}/publish",
        json={"row_version": project_version["row_version"]},
    )
    assert published.status_code == 200, published.text
    budget = client.post(
        "/api/v1/budgets",
        json={
            "project_id": target_project["id"],
            "code": "PRES-PROJECT-SCOPE",
            "name": "Presupuesto destino",
            "base_date": "2026-07-31",
        },
    ).json()
    budget = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={"classification": "cimentacion", "row_version": budget["row_version"]},
    ).json()

    response = client.post(
        f"/api/v1/budgets/{budget['id']}/sections/{budget['sections'][0]['id']}/items",
        json={
            "code": "CIM-0001",
            "description": "APU de otro proyecto",
            "quantity": "1.000000",
            "apu_version_id": published.json()["id"],
            "row_version": budget["row_version"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "APU_PROJECT_MISMATCH"


def test_budget_rejects_apu_with_a_different_official_classification(client):
    project = create_project(client)
    source = create_library_apu(client, classification="preliminares")
    budget = client.post(
        "/api/v1/budgets",
        json={
            "project_id": project["id"],
            "code": "PRES-CLASSIFICATION",
            "name": "Presupuesto clasificado",
            "base_date": "2026-07-31",
        },
    ).json()
    budget = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={"classification": "cimentacion", "row_version": budget["row_version"]},
    ).json()

    response = client.post(
        f"/api/v1/budgets/{budget['id']}/sections/{budget['sections'][0]['id']}/items",
        json={
            "code": "CIM-0001",
            "description": "APU de otra clasificación",
            "quantity": "1.000000",
            "apu_version_id": source["versions"][0]["id"],
            "row_version": budget["row_version"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "APU_CLASSIFICATION_MISMATCH"


def test_budget_sections_can_be_nested_only_inside_same_budget(client):
    project = create_project(client)
    first = client.post(
        "/api/v1/budgets",
        json={
            "project_id": project["id"],
            "code": "PRES-A",
            "name": "Presupuesto A",
            "base_date": "2026-07-31",
        },
    ).json()
    first = client.post(
        f"/api/v1/budgets/{first['id']}/sections",
        json={"classification": "preliminares", "row_version": first["row_version"]},
    ).json()
    parent = first["sections"][0]
    second = client.post(
        "/api/v1/budgets",
        json={
            "project_id": project["id"],
            "code": "PRES-B",
            "name": "Presupuesto B",
            "base_date": "2026-07-31",
        },
    ).json()

    response = client.post(
        f"/api/v1/budgets/{second['id']}/sections",
        json={
            "classification": "drenes_subdrenes",
            "parent_id": parent["id"],
            "row_version": second["row_version"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "INVALID_SECTION_PARENT"


def test_publish_freezes_budget_and_duplicate_creates_revision(client):
    budget, _ = create_budget_with_item(client)
    published_response = client.post(
        f"/api/v1/budgets/{budget['id']}/publish",
        json={"row_version": budget["row_version"], "reason": "Entrega inicial"},
    )
    assert published_response.status_code == 200, published_response.text
    published = published_response.json()
    assert published["status"] == "published"
    assert published["total_cents"] == 16443

    immutable = client.post(
        f"/api/v1/budgets/{budget['id']}/sections",
        json={"classification": "acabados", "row_version": published["row_version"]},
    )
    assert immutable.status_code == 409
    assert immutable.json()["error"]["code"] == "BUDGET_IMMUTABLE"

    duplicate_response = client.post(
        f"/api/v1/budgets/{budget['id']}/duplicate",
        json={"reason": "Revisión del cliente"},
    )
    assert duplicate_response.status_code == 201, duplicate_response.text
    duplicate = duplicate_response.json()
    assert duplicate["revision_number"] == 2
    assert duplicate["status"] == "draft"
    assert duplicate["previous_budget_id"] == published["id"]
    assert duplicate["sections"][0]["items"][0]["subtotal_cents"] == 16443

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "budget", "entity_id": duplicate["id"]},
    ).json()
    assert [event["action"] for event in events] == ["duplicate"]


def test_budget_summary_and_audit_are_available(client):
    budget, _ = create_budget_with_item(client)
    summary_response = client.get(f"/api/v1/budgets/{budget['id']}/summary")
    assert summary_response.status_code == 200, summary_response.text
    summary = summary_response.json()
    assert summary == {
        "budget_id": budget["id"],
        "currency": "USD",
        "direct_total_cents": 16443,
        "adjustment_total_cents": 0,
        "total_cents": 16443,
        "cost_type_totals": [
            {"cost_type": "direct", "total_cents": 16443},
            {"cost_type": "indirect", "total_cents": 0},
            {"cost_type": "tax", "total_cents": 0},
        ],
        "resource_category_totals": [
            {"category": "material", "total_cents": 16443},
        ],
        "section_totals": [
            {
                "section_id": budget["sections"][0]["id"],
                "code": "CIM",
                "name": "CIMENTACI\u00d3N",
                "total_cents": 16443,
            }
        ],
    }

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "budget", "entity_id": budget["id"]},
    ).json()
    assert {event["action"] for event in events} >= {"create", "update"}


def test_budget_summary_sections_follow_official_catalog_order(client):
    published_by_classification = {
        classification: create_library_apu(client, classification=classification)["versions"][0]
        for classification in ["acabados", "preliminares"]
    }
    budget = create_draft_budget(client, code="PRES-ORDER")

    for classification in ["acabados", "preliminares"]:
        section_response = client.post(
            f"/api/v1/budgets/{budget['id']}/sections",
            json={"classification": classification, "row_version": budget["row_version"]},
        )
        assert section_response.status_code == 201, section_response.text
        budget = section_response.json()
        section = next(item for item in budget["sections"] if item["classification"] == classification)
        item_response = client.post(
            f"/api/v1/budgets/{budget['id']}/sections/{section['id']}/items",
            json={
                "code": f"{section['code']}-0001",
                "description": f"Partida {classification}",
                "quantity": "1.000000",
                "apu_version_id": published_by_classification[classification]["id"],
                "row_version": budget["row_version"],
            },
        )
        assert item_response.status_code == 201, item_response.text
        budget = item_response.json()

    summary = client.get(f"/api/v1/budgets/{budget['id']}/summary").json()
    assert [section["code"] for section in summary["section_totals"]] == ["PRE", "ACA"]
    assert [section["total_cents"] for section in summary["section_totals"]] == [6577, 6577]


def test_published_budget_keeps_item_price_after_new_apu_version_is_published(client):
    budget, source_version = create_budget_with_item(client)
    published_budget = client.post(
        f"/api/v1/budgets/{budget['id']}/publish",
        json={"row_version": budget["row_version"]},
    )
    assert published_budget.status_code == 200, published_budget.text

    new_version = client.post(
        f"/api/v1/apus/{source_version['apu_id']}/versions/{source_version['id']}/duplicate",
        json={"reason": "Actualizar indirectos"},
    )
    assert new_version.status_code == 201, new_version.text
    updated_version = client.patch(
        f"/api/v1/apus/{source_version['apu_id']}/versions/{new_version.json()['id']}",
        json={"indirect_rate": "0.150000", "row_version": new_version.json()["row_version"]},
    )
    assert updated_version.status_code == 200, updated_version.text
    republished = client.post(
        f"/api/v1/apus/{source_version['apu_id']}/versions/{new_version.json()['id']}/publish",
        json={"row_version": updated_version.json()["row_version"]},
    )
    assert republished.status_code == 200, republished.text
    assert republished.json()["unit_price_cents"] > source_version["unit_price_cents"]

    snapshot = client.get(f"/api/v1/budgets/{budget['id']}").json()
    item = snapshot["sections"][0]["items"][0]
    assert snapshot["status"] == "published"
    assert item["apu_version_id"] == source_version["id"]
    assert item["unit_price_cents"] == 6577
    assert item["subtotal_cents"] == 16443


def test_adjustment_cost_type_is_explicit_and_decimal_scale_is_strict(client):
    budget, _ = create_budget_with_item(client)
    tax_response = client.post(
        f"/api/v1/budgets/{budget['id']}/adjustments",
        json={
            "name": "Tributo municipal", "cost_type": "tax", "kind": "percentage",
            "rate": "0.130000", "base": "direct", "row_version": budget["row_version"],
        },
    )
    assert tax_response.status_code == 201, tax_response.text
    adjusted = tax_response.json()
    assert adjusted["adjustments"][0]["cost_type"] == "tax"

    summary = client.get(f"/api/v1/budgets/{budget['id']}/summary").json()
    assert summary["cost_type_totals"] == [
        {"cost_type": "direct", "total_cents": 16443},
        {"cost_type": "indirect", "total_cents": 0},
        {"cost_type": "tax", "total_cents": 2138},
    ]

    invalid = client.post(
        f"/api/v1/budgets/{budget['id']}/adjustments",
        json={
            "name": "Precision invalida", "cost_type": "indirect", "kind": "percentage",
            "rate": "0.1234567", "base": "direct", "row_version": adjusted["row_version"],
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "VALIDATION_ERROR"


def test_budget_quantity_rejects_more_than_six_decimal_places(client):
    budget, apu_version = create_budget_with_item(client)
    section = budget["sections"][0]
    response = client.post(
        f"/api/v1/budgets/{budget['id']}/sections/{section['id']}/items",
        json={
            "code": "01.002", "description": "Precision invalida",
            "quantity": "1.1234567", "apu_version_id": apu_version["id"],
            "row_version": budget["row_version"],
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_budget_code_and_display_number_are_generated(client):
    project = create_project(client)
    response = client.post(
        "/api/v1/budgets",
        json={"project_id": project["id"], "name": "Presupuesto simple", "base_date": "2026-08-02"},
    )
    assert response.status_code == 201
    assert response.json()["code"] == "PRES-0001"
    assert response.json()["display_number"] == 1
