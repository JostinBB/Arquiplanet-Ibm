from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.locations import repository
from app.locations.schemas import (
    CantonRead,
    CountryRead,
    LocationCatalogReleaseRead,
    LocationSearchRead,
    ParishRead,
    ProvinceRead,
)


router = APIRouter(prefix="/locations", tags=["locations"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/search", response_model=list[LocationSearchRead])
def search_locations(
    session: SessionDependency,
    q: Annotated[str, Query(min_length=1, max_length=100)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
):
    return [
        LocationSearchRead.from_parish(parish)
        for parish in repository.search_locations(session, q, limit)
    ]


@router.get("/default", response_model=LocationSearchRead)
def default_location(session: SessionDependency):
    return LocationSearchRead.from_parish(repository.default_location(session))


@router.get("/catalog-release", response_model=LocationCatalogReleaseRead)
def catalog_release(session: SessionDependency):
    return repository.current_catalog_release(session)


@router.get("/countries", response_model=list[CountryRead])
def countries(session: SessionDependency):
    return repository.list_countries(session)


@router.get("/countries/{country_id}/provinces", response_model=list[ProvinceRead])
def provinces(country_id: UUID, session: SessionDependency):
    return repository.list_provinces(session, country_id)


@router.get("/provinces/{province_id}/cantons", response_model=list[CantonRead])
def province_cantons(province_id: UUID, session: SessionDependency):
    return repository.list_province_cantons(session, province_id)


@router.get("/cantons", response_model=list[CantonRead])
def cantons(
    session: SessionDependency,
    province: Annotated[str, Query(min_length=1)] = "Azuay",
):
    return repository.list_cantons(session, province)


@router.get("/cantons/{canton_id}/parishes", response_model=list[ParishRead])
def parishes(canton_id: UUID, session: SessionDependency):
    return repository.list_parishes(session, canton_id)
