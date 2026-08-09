from uuid import NAMESPACE_URL, UUID, uuid5

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.catalog_models import WorkClassification
from app.core.catalogs import WORK_CLASSIFICATIONS
from app.locations.models import Canton, Country, Parish, Province


AZUAY_CANTONS = (
    "Cuenca", "Camilo Ponce Enríquez", "Chordeleg", "El Pan", "Girón",
    "Guachapala", "Gualaceo", "Nabón", "Oña", "Paute", "Pucará",
    "San Fernando", "Santa Isabel", "Sevilla de Oro", "Sígsig",
)


def catalog_id(path: str) -> UUID:
    return uuid5(NAMESPACE_URL, f"arquiplanet:{path.casefold()}")


def seed_catalogs(session: Session) -> None:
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
        select(Province).where(Province.country_id == country.id, Province.name == "Azuay")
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
    for name in AZUAY_CANTONS:
        if session.scalar(select(Canton.id).where(Canton.province_id == province.id, Canton.name == name)) is None:
            session.add(Canton(
                id=catalog_id(f"canton:Ecuador:Azuay:{name}"),
                province_id=province.id,
                name=name,
                search_name=name.casefold(),
            ))
    session.flush()
    cuenca = session.scalar(select(Canton).where(Canton.province_id == province.id, Canton.name == "Cuenca"))
    if session.scalar(select(Parish.id).where(Parish.canton_id == cuenca.id, Parish.name == "Sayausí")) is None:
        session.add(Parish(
            id=catalog_id("parish:Ecuador:Azuay:Cuenca:Sayausí"),
            canton_id=cuenca.id,
            name="Sayausí",
            official_code="010165",
            search_name="sayausi",
            parish_type="rural",
        ))
    for order, (key, (name, _)) in enumerate(WORK_CLASSIFICATIONS.items(), start=1):
        if session.scalar(select(WorkClassification.id).where(WorkClassification.key == key)) is None:
            session.add(WorkClassification(
                id=catalog_id(f"classification:{key}"), key=key, name=name, sort_order=order
            ))
    session.commit()
