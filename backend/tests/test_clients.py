def client_payload(**overrides):
    return {
        "name": "María Vega",
        "client_type": "person",
        "identification": "0102030405",
        "email": "maria@example.com",
        **overrides,
    }


def test_create_search_update_and_archive_client(client):
    created = client.post("/api/v1/clients", json=client_payload())

    assert created.status_code == 201
    assert created.json()["display_number"] == 1
    assert created.json()["name"] == "María Vega"
    found = client.get("/api/v1/clients", params={"q": "vega"})
    assert found.status_code == 200
    assert [item["id"] for item in found.json()] == [created.json()["id"]]

    updated = client.patch(
        "/api/v1/clients/" + created.json()["id"],
        json={"phone": "+593 99 000 0000"},
    )
    assert updated.status_code == 200
    assert updated.json()["phone"] == "+593 99 000 0000"

    archived = client.post("/api/v1/clients/" + created.json()["id"] + "/archive")
    assert archived.status_code == 200
    assert archived.json()["archived_at"]
    assert client.get("/api/v1/clients").json() == []
    assert len(
        client.get("/api/v1/clients", params={"include_archived": True}).json()
    ) == 1

    events = client.get(
        "/api/v1/audit",
        params={"entity_type": "client", "entity_id": created.json()["id"]},
    ).json()
    assert [event["action"] for event in reversed(events)] == [
        "create",
        "update",
        "archive",
    ]
    assert len({event["correlation_id"] for event in events}) == 3


def test_duplicate_identification_is_rejected_without_partial_audit(client):
    first = client.post("/api/v1/clients", json=client_payload())
    duplicate = client.post(
        "/api/v1/clients",
        json=client_payload(name="Otra persona", identification=" 0102030405 "),
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "CLIENT_IDENTIFICATION_EXISTS"
    events = client.get("/api/v1/audit", params={"entity_type": "client"}).json()
    assert [event["action"] for event in events] == ["create"]


def test_client_validation_rejects_blank_name_bad_email_and_null_patch(client):
    blank = client.post("/api/v1/clients", json=client_payload(name="   "))
    invalid_email = client.post(
        "/api/v1/clients", json=client_payload(email="correo-invalido")
    )
    created = client.post(
        "/api/v1/clients", json=client_payload(identification="0999999999")
    )
    null_name = client.patch(
        "/api/v1/clients/" + created.json()["id"], json={"name": None}
    )

    assert blank.status_code == 422
    assert blank.json()["error"]["field"] == "name"
    assert invalid_email.status_code == 422
    assert invalid_email.json()["error"]["field"] == "email"
    assert created.status_code == 201
    assert null_name.status_code == 422
    assert null_name.json()["error"]["field"] == "name"


def test_missing_and_archived_client_cannot_be_mutated(client):
    missing = client.get("/api/v1/clients/00000000-0000-0000-0000-000000000001")
    created = client.post(
        "/api/v1/clients", json=client_payload(identification="0999999998")
    ).json()
    client.post("/api/v1/clients/" + created["id"] + "/archive")
    update = client.patch(
        "/api/v1/clients/" + created["id"], json={"phone": "07 000 0000"}
    )

    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "CLIENT_NOT_FOUND"
    assert update.status_code == 404
