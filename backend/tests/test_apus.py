from tests.test_resources import add_price, create_resource, create_unit
from app.apus import repository as apu_repository
from app.apus.models import Apu
from uuid import UUID


def create_apu_with_component(client) -> tuple[dict, dict, dict]:
    resource_unit = create_unit(client, code="saco")
    output_unit = create_unit(client, code="m3")
    resource = create_resource(client, resource_unit["id"])
    price = add_price(client, resource["id"], amount_cents=870, canton="Cuenca")

    response = client.post(
        "/api/v1/apus",
        json={
            "code": "APU-001",
            "name": "Hormigón simple",
            "description": "Hormigón preparado en obra",
            "output_unit_id": output_unit["id"],
            "base_date": "2026-07-31",
            "classification": "cimentacion",
        },
    )
    assert response.status_code == 201, response.text
    apu = response.json()
    version = apu["versions"][0]

    component_response = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/components",
        json={
            "resource_id": resource["id"],
            "resource_price_id": price["id"],
            "consumption_coefficient": "7.200000",
            "waste_rate": "0.050000",
            "performance": "12.000000",
            "sort_order": 1,
            "row_version": version["row_version"],
        },
    )
    assert component_response.status_code == 201, component_response.text
    return component_response.json(), resource, price


def test_apu_persists_normalized_work_classification(client, session):
    output_unit = create_unit(client, code="normalized-apu-output")

    response = client.post(
        "/api/v1/apus",
        json={
            "name": "Excavación normalizada",
            "output_unit_id": output_unit["id"],
            "base_date": "2026-07-31",
            "classification": "preliminares",
        },
    )

    assert response.status_code == 201, response.text
    stored = session.get(Apu, UUID(response.json()["id"]))
    assert stored.work_classification_id is not None


def create_draft_with_component(client, *, amount_cents: int, quantity: str) -> dict:
    resource_unit = create_unit(client, code="apu-price-resource")
    output_unit = create_unit(client, code="apu-price-output")
    resource = create_resource(client, resource_unit["id"])
    price = add_price(client, resource["id"], amount_cents=amount_cents)
    apu = client.post(
        "/api/v1/apus",
        json={
            "code": "APU-PRICE",
            "name": "APU con precio completo",
            "output_unit_id": output_unit["id"],
            "base_date": "2026-07-31",
            "classification": "cimentacion",
        },
    ).json()
    version = apu["versions"][0]
    component = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/components",
        json={
            "resource_id": resource["id"],
            "resource_price_id": price["id"],
            "input_quantity": quantity,
            "waste_rate": "0.000000",
            "row_version": version["row_version"],
        },
    )
    assert component.status_code == 201, component.text
    return component.json()["versions"][0]


def test_apu_price_adds_indirects_and_other_indirects(client):
    version = create_draft_with_component(client, amount_cents=1000, quantity="2.000000")
    updated = client.patch(
        f"/api/v1/apus/{version['apu_id']}/versions/{version['id']}",
        json={
            "indirect_rate": "0.150000",
            "other_indirect_cents": 25,
            "row_version": version["row_version"],
        },
    )

    assert updated.status_code == 200, updated.text
    payload = updated.json()
    assert payload["direct_cost_cents"] == 2000
    assert payload["indirect_cost_cents"] == 300
    assert payload["unit_price_cents"] == 2325


def test_apu_indirect_update_preserves_existing_notes(client):
    version = create_draft_with_component(client, amount_cents=1000, quantity="2.000000")
    noted = client.patch(
        f"/api/v1/apus/{version['apu_id']}/versions/{version['id']}",
        json={"notes": "Mantener esta nota", "row_version": version["row_version"]},
    )
    assert noted.status_code == 200, noted.text

    updated = client.patch(
        f"/api/v1/apus/{version['apu_id']}/versions/{version['id']}",
        json={"indirect_rate": "0.150000", "row_version": noted.json()["row_version"]},
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["notes"] == "Mantener esta nota"


def test_apu_recalculates_from_exact_component_values(client):
    apu, _, _ = create_apu_with_component(client)
    version = apu["versions"][0]

    response = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/recalculate",
        json={"row_version": version["row_version"]},
    )

    assert response.status_code == 200, response.text
    recalculated = response.json()
    assert recalculated["direct_cost_cents"] == 6577
    assert recalculated["components"][0]["unit_price_cents"] == 870
    assert recalculated["components"][0]["subtotal_cents"] == 6577


def test_publish_apu_freezes_version_and_exact_price(client):
    apu, resource, _ = create_apu_with_component(client)
    version = apu["versions"][0]
    add_price(client, resource["id"], amount_cents=999, captured_at="2026-07-30")

    published = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/publish",
        json={"row_version": version["row_version"], "reason": "Primera publicación"},
    )

    assert published.status_code == 200, published.text
    published_version = published.json()
    assert published_version["status"] == "published"
    assert published_version["direct_cost_cents"] == 6577
    assert published_version["components"][0]["unit_price_cents"] == 870

    edit = client.patch(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}",
        json={"notes": "No permitido", "row_version": published_version["row_version"]},
    )
    assert edit.status_code == 409
    assert edit.json()["error"]["code"] == "APU_VERSION_IMMUTABLE"


def test_duplicate_published_apu_creates_new_draft(client):
    apu, _, _ = create_apu_with_component(client)
    version = apu["versions"][0]
    published = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/publish",
        json={"row_version": version["row_version"]},
    ).json()

    duplicated = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/duplicate",
        json={"reason": "Actualizar precios"},
    )

    assert duplicated.status_code == 201, duplicated.text
    draft = duplicated.json()
    assert draft["version_number"] == 2
    assert draft["status"] == "draft"
    assert draft["components"][0]["unit_price_cents"] == published["components"][0]["unit_price_cents"]


def test_publish_requires_components(client):
    unit = create_unit(client, code="m2")
    apu = client.post(
        "/api/v1/apus",
        json={
            "code": "APU-EMPTY",
            "name": "APU sin componentes",
            "output_unit_id": unit["id"],
            "base_date": "2026-07-31",
            "classification": "cimentacion",
        },
    ).json()
    version = apu["versions"][0]

    response = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/publish",
        json={"row_version": version["row_version"]},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "PUBLISHING_BLOCKED"


def test_apu_actions_are_audited(client):
    apu, _, _ = create_apu_with_component(client)
    version = apu["versions"][0]
    client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/publish",
        json={"row_version": version["row_version"]},
    )

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "apu_version", "entity_id": version["id"]},
    ).json()
    assert {event["action"] for event in events} >= {"create", "update", "publish"}


def test_component_rejects_more_than_six_decimal_places(client):
    resource_unit = create_unit(client, code="decimal-unit")
    output_unit = create_unit(client, code="decimal-output")
    resource = create_resource(client, resource_unit["id"])
    price = add_price(client, resource["id"])
    apu = client.post(
        "/api/v1/apus",
        json={"code": "APU-DEC", "name": "Decimal", "output_unit_id": output_unit["id"], "base_date": "2026-07-31", "classification": "cimentacion"},
    ).json()
    version = apu["versions"][0]

    response = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/components",
        json={
            "resource_id": resource["id"], "resource_price_id": price["id"],
            "consumption_coefficient": "0.0005745", "waste_rate": "0.000000",
            "row_version": version["row_version"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_component_rejects_ambiguous_quantity_and_coefficient(client):
    resource_unit = create_unit(client, code="ambiguous-unit")
    output_unit = create_unit(client, code="ambiguous-output")
    resource = create_resource(client, resource_unit["id"])
    price = add_price(client, resource["id"])
    apu = client.post(
        "/api/v1/apus",
        json={
            "code": "APU-AMBIGUOUS",
            "name": "Ambiguo",
            "output_unit_id": output_unit["id"],
            "base_date": "2026-07-31",
            "classification": "cimentacion",
        },
    ).json()
    version = apu["versions"][0]

    response = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/components",
        json={
            "resource_id": resource["id"],
            "resource_price_id": price["id"],
            "input_quantity": "1.000000",
            "consumption_coefficient": "1.000000",
            "waste_rate": "0.000000",
            "row_version": version["row_version"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_component_price_must_be_valid_on_apu_base_date(client):
    resource_unit = create_unit(client, code="valid-unit")
    output_unit = create_unit(client, code="valid-output")
    resource = create_resource(client, resource_unit["id"])
    price = add_price(client, resource["id"], valid_to="2026-07-30")
    apu = client.post(
        "/api/v1/apus",
        json={"code": "APU-VALID", "name": "Vigencia", "output_unit_id": output_unit["id"], "base_date": "2026-07-31", "classification": "cimentacion"},
    ).json()
    version = apu["versions"][0]

    response = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/components",
        json={
            "resource_id": resource["id"], "resource_price_id": price["id"],
            "consumption_coefficient": "1.000000", "waste_rate": "0.000000",
            "row_version": version["row_version"],
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "RESOURCE_PRICE_NOT_VALID"


def test_draft_mutations_lock_the_version_row(client, monkeypatch):
    calls: list[bool] = []
    original = apu_repository.get_version

    def tracked(*args, **kwargs):
        calls.append(bool(kwargs.get("for_update")))
        return original(*args, **kwargs)

    monkeypatch.setattr(apu_repository, "get_version", tracked)
    create_apu_with_component(client)
    assert True in calls


def test_apu_has_a_stable_human_number(client):
    apu, _, _ = create_apu_with_component(client)
    assert apu["display_number"] == 1
