from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.clients import repository
from app.clients.models import Client
from app.clients.schemas import ClientCreate, ClientRead, ClientUpdate
from app.core.audit import write_audit_event
from app.core.codes import next_number
from app.core.errors import DomainError


def _snapshot(client: Client) -> dict:
    return ClientRead.model_validate(client).model_dump(mode="json")


def require_client(
    session: Session,
    client_id: UUID,
    *,
    include_archived: bool = False,
    for_update: bool = False,
) -> Client:
    client = repository.get_client(
        session,
        client_id,
        include_archived=include_archived,
        for_update=for_update,
    )
    if client is None:
        raise DomainError(
            "CLIENT_NOT_FOUND",
            "Cliente no encontrado.",
            status_code=404,
        )
    return client


def _require_unique_identification(
    session: Session,
    identification: str | None,
    *,
    current_id: UUID | None = None,
) -> None:
    if not identification:
        return
    existing = repository.by_identification(session, identification)
    if existing is not None and existing.id != current_id:
        raise DomainError(
            "CLIENT_IDENTIFICATION_EXISTS",
            "Ya existe un cliente con esa identificación.",
            status_code=409,
            field="identification",
        )


def build_client(
    session: Session,
    data: ClientCreate,
    correlation_id: UUID,
) -> Client:
    _require_unique_identification(session, data.identification)
    client = Client(
        display_number=next_number(session, "client"),
        **data.model_dump(),
    )
    session.add(client)
    session.flush()
    write_audit_event(
        session,
        entity_type="client",
        entity_id=client.id,
        action="create",
        before=None,
        after=_snapshot(client),
        correlation_id=correlation_id,
    )
    return client


def create_client(
    session: Session,
    data: ClientCreate,
    correlation_id: UUID,
) -> Client:
    try:
        client = build_client(session, data, correlation_id)
        session.commit()
        return client
    except IntegrityError as error:
        session.rollback()
        raise DomainError(
            "CLIENT_IDENTIFICATION_EXISTS",
            "Ya existe un cliente con esa identificación.",
            status_code=409,
            field="identification",
        ) from error
    except Exception:
        session.rollback()
        raise


def update_client(
    session: Session,
    client_id: UUID,
    data: ClientUpdate,
    correlation_id: UUID,
) -> Client:
    try:
        client = require_client(session, client_id, for_update=True)
        updates = data.model_dump(exclude_unset=True)
        if not updates:
            return client
        _require_unique_identification(
            session,
            updates.get("identification", client.identification),
            current_id=client.id,
        )
        before = _snapshot(client)
        for field, value in updates.items():
            setattr(client, field, value)
        session.flush()
        write_audit_event(
            session,
            entity_type="client",
            entity_id=client.id,
            action="update",
            before=before,
            after=_snapshot(client),
            correlation_id=correlation_id,
        )
        session.commit()
        return client
    except IntegrityError as error:
        session.rollback()
        raise DomainError(
            "CLIENT_IDENTIFICATION_EXISTS",
            "Ya existe un cliente con esa identificación.",
            status_code=409,
            field="identification",
        ) from error
    except Exception:
        session.rollback()
        raise


def archive_client(
    session: Session,
    client_id: UUID,
    correlation_id: UUID,
) -> Client:
    try:
        client = require_client(session, client_id, for_update=True)
        before = _snapshot(client)
        client.archived_at = datetime.now(UTC)
        session.flush()
        write_audit_event(
            session,
            entity_type="client",
            entity_id=client.id,
            action="archive",
            before=before,
            after=_snapshot(client),
            correlation_id=correlation_id,
        )
        session.commit()
        return client
    except Exception:
        session.rollback()
        raise
