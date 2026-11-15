from uuid import UUID

from app.resources.models import Resource
from tests.test_projects import create_project


def create_unit(client, *, code: str = "saco") -> dict:
    response = client.post(
        "/api/v1/units",
        json={
            "code": code,
            "name": "Saco de 50 kg",
            "symbol": "saco",
            "dimension": "count",
            "display_precision": 3,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_resource(client, unit_id: str) -> dict:
    response = client.post(
        "/api/v1/resources",
        json={
            "code": "MAT-001",
            "name": "Cemento Portland",
            "category": "material",
            "unit_id": unit_id,
            "description": "Saco de cemento de uso general",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_resource_code_is_generated_when_omitted(client):
    unit = create_unit(client)
    first = client.post(
        "/api/v1/resources",
        json={"name": "Arena", "category": "material", "unit_id": unit["id"]},
    )
    second = client.post(
        "/api/v1/resources",
        json={"name": "Grava", "category": "material", "unit_id": unit["id"]},
    )

    assert first.status_code == second.status_code == 201
    assert first.json()["code"] == "MAT-0001"
    assert second.json()["code"] == "MAT-0002"
    assert [first.json()["display_number"], second.json()["display_number"]] == [1, 2]


def test_explicit_matching_code_advances_automatic_resource_codes(client):
    unit = create_unit(client)
    imported = client.post(
        "/api/v1/resources",
        json={
            "code": "MAT-0001",
            "name": "Material importado",
            "category": "material",
            "unit_id": unit["id"],
        },
    )
    generated = client.post(
        "/api/v1/resources",
        json={"name": "Arena", "category": "material", "unit_id": unit["id"]},
    )

    assert imported.status_code == 201
    assert generated.status_code == 201
    assert generated.json()["code"] == "MAT-0002"


def test_generated_code_skips_legacy_explicit_code_without_a_counter(client, session):
    unit = create_unit(client)
    session.add(
        Resource(
            code="MAT-0001",
            name="Material legado",
            category="material",
            unit_id=UUID(unit["id"]),
        )
    )
    session.commit()

    generated = client.post(
        "/api/v1/resources",
        json={"name": "Arena", "category": "material", "unit_id": unit["id"]},
    )

    assert generated.status_code == 201
    assert generated.json()["code"] == "MAT-0002"


def add_price(client, resource_id: str, **overrides) -> dict:
    cantons = client.get("/api/v1/locations/cantons", params={"province": "Azuay"}).json()
    requested_canton = overrides.pop("canton", None)
    location = (
        {"canton_id": next(item["id"] for item in cantons if item["name"] == requested_canton)}
        if requested_canton
        else {"province_id": cantons[0]["province_id"]}
    )
    payload = {
        "amount_cents": 870,
        "source": "Proveedor demo",
        "supplier": "Ferretería Cuenca",
        **location,
        "captured_at": "2026-07-15",
        "valid_from": "2026-07-01",
        "valid_to": None,
        "tax_included": False,
        "tax_rate": "0.050000",
    }
    payload.update(overrides)
    response = client.post(f"/api/v1/resources/{resource_id}/prices", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def test_resource_price_suggestion_prioritizes_canton(client):
    project = create_project(client)
    unit = create_unit(client)
    resource = create_resource(client, unit["id"])
    province_price = add_price(client, resource["id"])
    canton_price = add_price(
        client,
        resource["id"],
        amount_cents=895,
        canton="Cuenca",
        captured_at="2026-07-10",
    )

    response = client.get(
        f"/api/v1/resources/{resource['id']}/prices/suggestions",
        params={"project_id": project["id"]},
    )

    assert response.status_code == 200
    suggestions = response.json()
    assert suggestions[0]["id"] == canton_price["id"]
    assert suggestions[1]["id"] == province_price["id"]


def test_resource_archive_preserves_record_and_audit(client):
    unit = create_unit(client)
    resource = create_resource(client, unit["id"])

    archived = client.post(f"/api/v1/resources/{resource['id']}/archive")
    assert archived.status_code == 200
    assert archived.json()["archived_at"] is not None
    assert client.get(f"/api/v1/resources/{resource['id']}").status_code == 404
    assert client.get(
        f"/api/v1/resources/{resource['id']}",
        params={"include_archived": True},
    ).status_code == 200

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "resource", "entity_id": resource["id"]},
    ).json()
    assert {event["action"] for event in events} == {"create", "archive"}


def test_negative_price_is_rejected(client):
    unit = create_unit(client)
    resource = create_resource(client, unit["id"])
    province_id = client.get("/api/v1/locations/cantons").json()[0]["province_id"]

    response = client.post(
        f"/api/v1/resources/{resource['id']}/prices",
        json={
            "amount_cents": -1,
            "source": "Inválido",
            "province_id": province_id,
            "captured_at": "2026-07-31",
            "valid_from": "2026-07-31",
            "tax_included": False,
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_published_resource_technical_identity_is_immutable(client):
    from tests.test_apus import create_apu_with_component

    apu, resource, _ = create_apu_with_component(client)
    version = apu["versions"][0]
    published = client.post(
        f"/api/v1/apus/{apu['id']}/versions/{version['id']}/publish",
        json={"row_version": version["row_version"]},
    )
    assert published.status_code == 200
    other_unit = create_unit(client, code="kg")

    response = client.patch(
        f"/api/v1/resources/{resource['id']}",
        json={"unit_id": other_unit["id"]},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RESOURCE_PUBLISHED_REFERENCE"


def test_resource_tax_rate_rejects_more_than_six_decimal_places(client):
    unit = create_unit(client)
    resource = create_resource(client, unit["id"])
    province_id = client.get("/api/v1/locations/cantons").json()[0]["province_id"]
    response = client.post(
        f"/api/v1/resources/{resource['id']}/prices",
        json={
            "amount_cents": 100, "source": "Precision", "province_id": province_id,
            "captured_at": "2026-07-31", "valid_from": "2026-07-31",
            "tax_included": False, "tax_rate": "0.1234567",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
