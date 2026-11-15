from datetime import date
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.resources.models import Resource, ResourcePrice


def get_resource(
    session: Session,
    resource_id: UUID,
    *,
    include_archived: bool = False,
    for_update: bool = False,
) -> Resource | None:
    statement = select(Resource).where(Resource.id == resource_id)
    if not include_archived:
        statement = statement.where(Resource.archived_at.is_(None))
    if for_update:
        statement = statement.with_for_update(of=Resource).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def get_resource_by_code(session: Session, code: str) -> Resource | None:
    return session.scalar(select(Resource).where(Resource.code == code))


def list_resources(session: Session, *, include_archived: bool = False) -> list[Resource]:
    statement = select(Resource)
    if not include_archived:
        statement = statement.where(Resource.archived_at.is_(None))
    return list(session.scalars(statement.order_by(Resource.name)).all())


def list_prices(session: Session, resource_id: UUID) -> list[ResourcePrice]:
    return list(
        session.scalars(
            select(ResourcePrice)
            .where(ResourcePrice.resource_id == resource_id)
            .order_by(ResourcePrice.captured_at.desc(), ResourcePrice.created_at.desc())
        ).all()
    )


def valid_prices(session: Session, resource_id: UUID, base_date: date) -> list[ResourcePrice]:
    return list(
        session.scalars(
            select(ResourcePrice).where(
                ResourcePrice.resource_id == resource_id,
                ResourcePrice.valid_from <= base_date,
                or_(ResourcePrice.valid_to.is_(None), ResourcePrice.valid_to >= base_date),
            )
        ).all()
    )
