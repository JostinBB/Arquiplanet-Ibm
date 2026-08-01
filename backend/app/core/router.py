from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.core.models import AuditEvent


router = APIRouter(tags=["audit"])


@router.get("/audit")
def list_audit_events(
    session: Annotated[Session, Depends(get_session)],
    entity_type: str | None = None,
    entity_id: UUID | None = None,
    action: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
) -> list[dict[str, object]]:
    statement = select(AuditEvent)
    if entity_type:
        statement = statement.where(AuditEvent.entity_type == entity_type)
    if entity_id:
        statement = statement.where(AuditEvent.entity_id == entity_id)
    if action:
        statement = statement.where(AuditEvent.action == action)
    events = session.scalars(
        statement.order_by(AuditEvent.created_at.desc()).limit(limit)
    ).all()
    return [
        {
            "id": event.id,
            "actor": event.actor,
            "entity_type": event.entity_type,
            "entity_id": event.entity_id,
            "action": event.action,
            "before": event.before_values,
            "after": event.after_values,
            "reason": event.reason,
            "correlation_id": event.correlation_id,
            "created_at": event.created_at,
        }
        for event in events
    ]
