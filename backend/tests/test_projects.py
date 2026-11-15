from datetime import date


def create_project(client, *, code: str = "PRJ-001") -> dict:
    cuenca = client.get("/api/v1/locations/cantons", params={"province": "Azuay"}).json()[0]
    response = client.post(
        "/api/v1/projects",
        json={
            "code": code,
            "name": "Casa Bellavista",
            "description": "Vivienda unifamiliar",
            "canton_id": cuenca["id"],
            "currency": "USD",
            "base_date": date(2026, 7, 31).isoformat(),
            "default_indirect_rate": "0.120000",
            "default_tax_rate": "0.130000",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_create_list_update_and_archive_project(client):
    project = create_project(client)
    assert project["code"] == "PRJ-001"
    assert project["default_tax_rate"] == "0.130000"

    listed = client.get("/api/v1/projects").json()
    assert [item["id"] for item in listed] == [project["id"]]

    updated = client.patch(
        f"/api/v1/projects/{project['id']}",
        json={"name": "Casa Bellavista Actualizada"},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Casa Bellavista Actualizada"

    archived = client.post(f"/api/v1/projects/{project['id']}/archive")
    assert archived.status_code == 200
    assert archived.json()["archived_at"] is not None
    assert client.get("/api/v1/projects").json() == []
    assert client.get("/api/v1/projects", params={"include_archived": True}).json()[0]["id"] == project["id"]


def test_duplicate_project_code_returns_conflict(client):
    create_project(client)
    cuenca = client.get("/api/v1/locations/cantons", params={"province": "Azuay"}).json()[0]
    response = client.post(
        "/api/v1/projects",
        json={
            "code": "PRJ-001",
            "name": "Otro proyecto",
            "canton_id": cuenca["id"],
            "base_date": "2026-07-31",
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "PROJECT_CODE_EXISTS"


def test_project_mutations_are_audited(client):
    project = create_project(client)
    client.patch(f"/api/v1/projects/{project['id']}", json={"name": "Nombre nuevo"})

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "project", "entity_id": project["id"]},
    ).json()
    assert {event["action"] for event in events} == {"create", "update"}
    assert all(event["actor"] == "local-admin" for event in events)


def test_project_rates_reject_more_than_six_decimal_places(client):
    cuenca = client.get("/api/v1/locations/cantons", params={"province": "Azuay"}).json()[0]
    response = client.post(
        "/api/v1/projects",
        json={
            "code": "PRJ-DEC", "name": "Precision", "canton_id": cuenca["id"], "base_date": "2026-07-31",
            "default_indirect_rate": "0.1234567",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_project_code_and_display_number_are_generated(client):
    cuenca = client.get("/api/v1/locations/cantons").json()[0]
    payload = {"name": "Proyecto simple", "canton_id": cuenca["id"], "base_date": "2026-08-02"}
    first = client.post("/api/v1/projects", json=payload)
    second = client.post("/api/v1/projects", json={**payload, "name": "Proyecto dos"})
    assert first.status_code == second.status_code == 201
    assert [first.json()["code"], second.json()["code"]] == ["PRJ-0001", "PRJ-0002"]
    assert [first.json()["display_number"], second.json()["display_number"]] == [1, 2]
