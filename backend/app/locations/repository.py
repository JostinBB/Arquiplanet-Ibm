from uuid import UUID

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.locations.importer import normalize_search
from app.locations.models import Canton, Country, LocationCatalogRelease, Parish, Province


def list_countries(session: Session) -> list[Country]:
    return list(
        session.scalars(
            select(Country)
            .where(Country.is_active.is_(True))
            .order_by(Country.name)
        ).all()
    )


def list_provinces(session: Session, country_id: UUID) -> list[Province]:
    if session.get(Country, country_id) is None:
        raise DomainError(
            "COUNTRY_NOT_FOUND",
            "Selecciona un país válido.",
            status_code=404,
        )
    return list(
        session.scalars(
            select(Province)
            .where(
                Province.country_id == country_id,
                Province.is_active.is_(True),
            )
            .order_by(Province.name)
        ).all()
    )


def list_province_cantons(session: Session, province_id: UUID) -> list[Canton]:
    if session.get(Province, province_id) is None:
        raise DomainError(
            "PROVINCE_NOT_FOUND",
            "Selecciona una provincia válida.",
            status_code=404,
        )
    return list(
        session.scalars(
            select(Canton)
            .where(
                Canton.province_id == province_id,
                Canton.is_active.is_(True),
            )
            .order_by(case((Canton.name == "Cuenca", 0), else_=1), Canton.name)
        ).all()
    )


def list_cantons(session: Session, province_name: str) -> list[Canton]:
    return list(session.scalars(
        select(Canton)
        .join(Province)
        .where(
            Province.name == province_name,
            Province.is_active.is_(True),
            Canton.is_active.is_(True),
        )
        .order_by(case((Canton.name == "Cuenca", 0), else_=1), Canton.name)
    ).all())


def list_parishes(session: Session, canton_id: UUID) -> list[Parish]:
    if session.get(Canton, canton_id) is None:
        raise DomainError("CANTON_NOT_FOUND", "Selecciona una ciudad válida.", status_code=404)
    return list(session.scalars(
        select(Parish)
        .where(Parish.canton_id == canton_id, Parish.is_active.is_(True))
        .order_by(Parish.name)
    ).all())


def validate_location(
    session: Session, canton_id: UUID, parish_id: UUID | None
) -> tuple[Canton, Parish | None]:
    canton = session.get(Canton, canton_id)
    if canton is None:
        raise DomainError(
            "CANTON_NOT_FOUND", "Selecciona una ciudad válida.", status_code=422, field="canton_id"
        )
    if not canton.is_active:
        raise DomainError(
            "LOCATION_INACTIVE",
            "La ciudad seleccionada ya no está activa en el catálogo territorial.",
            status_code=422,
            field="canton_id",
        )
    parish = session.get(Parish, parish_id) if parish_id else None
    if parish_id and parish is None:
        raise DomainError(
            "PARISH_NOT_FOUND", "Selecciona una parroquia válida.", status_code=422, field="parish_id"
        )
    if parish is not None and parish.canton_id != canton.id:
        raise DomainError(
            "PARISH_CANTON_MISMATCH",
            "La parroquia no pertenece a la ciudad seleccionada.",
            status_code=422,
            field="parish_id",
        )
    if parish is not None and not parish.is_active:
        raise DomainError(
            "LOCATION_INACTIVE",
            "La parroquia seleccionada ya no está activa en el catálogo territorial.",
            status_code=422,
            field="parish_id",
        )
    return canton, parish


def search_locations(session: Session, query: str, limit: int) -> list[Parish]:
    normalized = normalize_search(query)
    if not normalized:
        return []
    pattern = f"%{normalized}%"
    prefix = f"{normalized}%"
    return list(
        session.scalars(
            select(Parish)
            .where(
                Parish.is_active.is_(True),
                Parish.search_name.like(pattern),
            )
            .order_by(
                case((Parish.search_name.like(prefix), 0), else_=1),
                Parish.name,
                Parish.official_code,
            )
            .limit(limit)
        ).all()
    )


def default_location(session: Session) -> Parish:
    parish = session.scalar(
        select(Parish).where(
            Parish.official_code == "010160",
            Parish.is_active.is_(True),
        )
    )
    if parish is None:
        raise DomainError(
            "DEFAULT_LOCATION_MISSING",
            "No se encontró Paccha en el catálogo territorial activo.",
            status_code=500,
        )
    return parish


def current_catalog_release(session: Session) -> LocationCatalogRelease:
    release = session.scalar(
        select(LocationCatalogRelease).order_by(
            LocationCatalogRelease.effective_date.desc(),
            LocationCatalogRelease.imported_at.desc(),
        )
    )
    if release is None:
        raise DomainError(
            "LOCATION_CATALOG_MISSING",
            "El catálogo territorial oficial todavía no está cargado.",
            status_code=503,
        )
    return release


def ecuador(session: Session) -> Country:
    return session.scalar(select(Country).where(Country.iso_code == "EC"))


def azuay(session: Session) -> Province:
    return session.scalar(select(Province).where(Province.name == "Azuay"))


def cuenca(session: Session) -> Canton:
    return session.scalar(select(Canton).join(Province).where(Province.name == "Azuay", Canton.name == "Cuenca"))


def sayausi(session: Session) -> Parish | None:
    canton = cuenca(session)
    return session.scalar(select(Parish).where(Parish.canton_id == canton.id, Parish.name == "Sayausí"))
