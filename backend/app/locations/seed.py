from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.catalog_models import WorkClassification
from app.core.catalogs import WORK_CLASSIFICATIONS
from app.locations.importer import import_location_catalog
from app.locations.models import Canton, Country, LocationCatalogRelease, Parish, Province


AZUAY_CANTONS = {
    "Cuenca": "0101",
    "Girón": "0102",
    "Gualaceo": "0103",
    "Nabón": "0104",
    "Paute": "0105",
    "Pucará": "0106",
    "San Fernando": "0107",
    "Santa Isabel": "0108",
    "Sígsig": "0109",
    "Oña": "0110",
    "Chordeleg": "0111",
    "El Pan": "0112",
    "Sevilla de Oro": "0113",
    "Guachapala": "0114",
    "Camilo Ponce Enríquez": "0115",
}


def catalog_id(path: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"arquiplanet:{path.casefold()}")


def _seed_work_classifications(session: Session) -> None:
    for order, (key, (name, _)) in enumerate(WORK_CLASSIFICATIONS.items(), start=1):
        if session.scalar(
            select(WorkClassification.id).where(WorkClassification.key == key)
        ) is None:
            session.add(
                WorkClassification(
                    id=catalog_id(f"classification:{key}"),
                    key=key,
                    name=name,
                    sort_order=order,
                )
            )


def seed_minimal_catalogs(session: Session) -> None:
    """Fast deterministic catalog for isolated unit tests."""
    country = session.scalar(select(Country).where(Country.iso_code == "EC"))
    if country is None:
        country = Country(
            id=catalog_id("country:Ecuador"),
            iso_code="EC",
            name="Ecuador",
            official_code="EC",
            search_name="ecuador",
        )
        session.add(country)
        session.flush()
    province = session.scalar(
        select(Province).where(
            Province.country_id == country.id,
            Province.name == "Azuay",
        )
    )
    if province is None:
        province = Province(
            id=catalog_id("province:Ecuador:Azuay"),
            country_id=country.id,
            name="Azuay",
            official_code="01",
            search_name="azuay",
        )
        session.add(province)
        session.flush()
    for name, official_code in AZUAY_CANTONS.items():
        canton = session.scalar(
            select(Canton).where(
                Canton.province_id == province.id,
                Canton.name == name,
            )
        )
        if canton is None:
            canton = Canton(
                id=catalog_id(f"canton:Ecuador:Azuay:{name}"),
                province_id=province.id,
                name=name,
                official_code=official_code,
                search_name=name.casefold(),
            )
            session.add(canton)
    session.flush()
    cuenca = session.scalar(
        select(Canton).where(
            Canton.province_id == province.id,
            Canton.name == "Cuenca",
        )
    )
    for name, official_code in (("Paccha", "010160"), ("Sayausí", "010165")):
        if session.scalar(
            select(Parish.id).where(
                Parish.canton_id == cuenca.id,
                Parish.name == name,
            )
        ) is None:
            session.add(
                Parish(
                    id=catalog_id(f"parish:Ecuador:Azuay:Cuenca:{name}"),
                    canton_id=cuenca.id,
                    name=name,
                    official_code=official_code,
                    search_name=f"{name} Cuenca Azuay Ecuador".casefold(),
                    parish_type="rural",
                )
            )
    _seed_work_classifications(session)
    session.commit()


def seed_catalogs(session: Session) -> LocationCatalogRelease:
    """Load the attributed national DPA snapshot once and keep it idempotent."""
    try:
        release = import_location_catalog(session)
        _seed_work_classifications(session)
        session.commit()
        return release
    except Exception:
        session.rollback()
        raise
