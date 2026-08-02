from uuid import UUID

from sqlalchemy import case, select
from sqlalchemy.orm import Session

from app.core.errors import DomainError
from app.locations.models import Canton, Country, Parish, Province


def list_cantons(session: Session, province_name: str) -> list[Canton]:
    return list(session.scalars(
        select(Canton)
        .join(Province)
        .where(Province.name == province_name)
        .order_by(case((Canton.name == "Cuenca", 0), else_=1), Canton.name)
    ).all())


def list_parishes(session: Session, canton_id: UUID) -> list[Parish]:
    if session.get(Canton, canton_id) is None:
        raise DomainError("CANTON_NOT_FOUND", "Selecciona una ciudad válida.", status_code=404)
    return list(session.scalars(
        select(Parish).where(Parish.canton_id == canton_id).order_by(Parish.name)
    ).all())


def validate_location(
    session: Session, canton_id: UUID, parish_id: UUID | None
) -> tuple[Canton, Parish | None]:
    canton = session.get(Canton, canton_id)
    if canton is None:
        raise DomainError(
            "CANTON_NOT_FOUND", "Selecciona una ciudad válida.", status_code=422, field="canton_id"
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
    return canton, parish


def ecuador(session: Session) -> Country:
    return session.scalar(select(Country).where(Country.iso_code == "EC"))


def azuay(session: Session) -> Province:
    return session.scalar(select(Province).where(Province.name == "Azuay"))


def cuenca(session: Session) -> Canton:
    return session.scalar(select(Canton).join(Province).where(Province.name == "Azuay", Canton.name == "Cuenca"))


def sayausi(session: Session) -> Parish | None:
    canton = cuenca(session)
    return session.scalar(select(Parish).where(Parish.canton_id == canton.id, Parish.name == "Sayausí"))
