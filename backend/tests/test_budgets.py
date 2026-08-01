from tests.test_apus import create_apu_with_component
from tests.test_projects import create_project


def create_published_apu(client) -> dict:
    apu, _, _ = create_apu_with_component(client)
    version = apu["versions"][0]
    response = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/publish",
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
            "code": "01",
            "name": "Obra gris",
            "sort_order": 1,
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
    apu, _, _ = create_apu_with_component(client)
    draft_version = apu["versions"][0]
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
            "code": "01",
            "name": "Estructura",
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
        json={"code": "01", "name": "Padre", "row_version": first["row_version"]},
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
            "code": "01.01",
            "name": "Hijo inválido",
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
        json={"code": "02", "name": "Acabados", "row_version": published["row_version"]},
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
                "code": "01",
                "name": "Obra gris",
                "total_cents": 16443,
            }
        ],
    }

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "budget", "entity_id": budget["id"]},
    ).json()
    assert {event["action"] for event in events} >= {"create", "update"}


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
