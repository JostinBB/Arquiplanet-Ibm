from typing import Any
from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy.orm import Session

from app.core.models import AuditEvent


def write_audit_event(
    session: Session,
    *,
    entity_type: str,
    entity_id: UUID,
    action: str,
    before: dict[str, Any] | None,
    after: dict[str, Any] | None,
    correlation_id: UUID,
    reason: str | None = None,
) -> AuditEvent:
    event = AuditEvent(
        actor="local-admin",
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        before_values=jsonable_encoder(before) if before is not None else None,
        after_values=jsonable_encoder(after) if after is not None else None,
        reason=reason,
        correlation_id=correlation_id,
    )
    session.add(event)
    return event
