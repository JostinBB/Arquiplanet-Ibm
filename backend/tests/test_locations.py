from uuid import uuid4

from sqlalchemy import select

from app.locations.models import Canton, Parish


def _locations(session):
    cuenca = session.scalar(select(Canton).where(Canton.name == "Cuenca"))
    gualaceo = session.scalar(select(Canton).where(Canton.name == "Gualaceo"))
    sayausi = session.scalar(select(Parish).where(Parish.canton_id == cuenca.id, Parish.name == "Sayausí"))
    jadán = Parish(id=uuid4(), canton=gualaceo, name="Jadán")
    session.add(jadán)
    session.commit()
    return cuenca, gualaceo, sayausi, jadán


def test_azuay_cantons_put_cuenca_first(client, session):
    _locations(session)

    response = client.get("/api/v1/locations/cantons", params={"province": "Azuay"})

    assert response.status_code == 200
    names = [item["name"] for item in response.json()]
    assert names[0] == "Cuenca"
    assert {"Cuenca", "Gualaceo", "Sígsig"} <= set(names)


def test_project_rejects_parish_from_another_canton(client, session):
    cuenca, _, _, jadan = _locations(session)

    response = client.post(
        "/api/v1/projects",
        json={
            "code": "PRJ-001",
            "name": "Casa sencilla",
            "canton_id": str(cuenca.id),
            "parish_id": str(jadan.id),
            "base_date": "2026-08-02",
        },
    )

    assert response.status_code == 422
    assert response.json()["error"]["message"] == "La parroquia no pertenece a la ciudad seleccionada."
