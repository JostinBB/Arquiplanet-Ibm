from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.clients.models import Client


def get_client(
    session: Session,
    client_id: UUID,
    *,
    include_archived: bool = False,
    for_update: bool = False,
) -> Client | None:
    statement = select(Client).where(Client.id == client_id)
    if not include_archived:
        statement = statement.where(Client.archived_at.is_(None))
    if for_update:
        statement = statement.with_for_update(of=Client).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def by_identification(session: Session, identification: str) -> Client | None:
    return session.scalar(
        select(Client).where(Client.identification == identification)
    )


def list_clients(
    session: Session,
    *,
    query: str | None = None,
    include_archived: bool = False,
    limit: int = 100,
) -> list[Client]:
    statement = select(Client)
    if not include_archived:
        statement = statement.where(Client.archived_at.is_(None))
    if query and (normalized := query.strip()):
        pattern = f"%{normalized}%"
        statement = statement.where(
            or_(
                Client.name.ilike(pattern),
                Client.identification.ilike(pattern),
                Client.email.ilike(pattern),
                Client.phone.ilike(pattern),
            )
        )
    return list(
        session.scalars(statement.order_by(Client.name, Client.id).limit(limit)).all()
    )
