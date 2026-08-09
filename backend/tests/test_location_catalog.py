from sqlalchemy import func, select

from app.locations.models import Canton, LocationCatalogRelease, Parish, Province
from app.locations.seed import seed_catalogs


def test_official_catalog_seed_is_idempotent_and_national(session):
    first = seed_catalogs(session)
    second = seed_catalogs(session)

    assert first is not None
    assert second is not None
    assert first.id == second.id
    assert session.scalar(select(func.count(LocationCatalogRelease.id))) == 1
    assert session.scalar(select(func.count(Province.id))) == 25
    assert session.scalar(select(func.count(Canton.id))) == 223
    assert session.scalar(select(func.count(Parish.id))) == 1_318
    assert first.checksum == "866a5e984cae01c2c2ba2ebd7aa9dc1548821a8e4056b137b13c49922808e570"


def test_default_location_is_official_paccha(client, session):
    seed_catalogs(session)
    response = client.get("/api/v1/locations/default")

    assert response.status_code == 200
    assert response.json() == {
        "id": response.json()["id"],
        "official_code": "010160",
        "name": "Paccha",
        "parish_type": "rural",
        "canton_id": response.json()["canton_id"],
        "canton": "Cuenca",
        "province": "Azuay",
        "country": "Ecuador",
        "label": "Paccha — Cuenca — Azuay — Ecuador",
        "is_active": True,
    }


def test_location_search_is_accent_insensitive_and_bounded(client, session):
    seed_catalogs(session)
    paccha = client.get(
        "/api/v1/locations/search", params={"q": "pac", "limit": 20}
    )
    sayausi = client.get(
        "/api/v1/locations/search", params={"q": "sayausi", "limit": 20}
    )

    assert paccha.status_code == 200
    assert any(item["official_code"] == "010160" for item in paccha.json())
    assert sayausi.status_code == 200
    assert any(item["name"] == "Sayausí" for item in sayausi.json())
    assert len(paccha.json()) <= 20


def test_catalog_release_and_national_hierarchy_are_exposed(client, session):
    seed_catalogs(session)
    release = client.get("/api/v1/locations/catalog-release")
    countries = client.get("/api/v1/locations/countries")

    assert release.status_code == 200
    assert release.json()["version"] == "DPA-2026"
    assert release.json()["checksum"]
    assert countries.status_code == 200
    ecuador = next(item for item in countries.json() if item["official_code"] == "EC")
    provinces = client.get(f"/api/v1/locations/countries/{ecuador['id']}/provinces")
    assert provinces.status_code == 200
    azuay = next(item for item in provinces.json() if item["name"] == "Azuay")
    cantons = client.get(f"/api/v1/locations/provinces/{azuay['id']}/cantons")
    assert cantons.status_code == 200
    cuenca = next(item for item in cantons.json() if item["name"] == "Cuenca")
    parishes = client.get(f"/api/v1/locations/cantons/{cuenca['id']}/parishes")
    assert parishes.status_code == 200
    assert {"Paccha", "Sayausí", "Bellavista"} <= {
        item["name"] for item in parishes.json()
    }
