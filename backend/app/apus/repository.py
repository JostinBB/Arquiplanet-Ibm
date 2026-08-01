from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.apus.models import Apu, ApuVersion


def get_apu(session: Session, apu_id: UUID, *, include_archived: bool = False) -> Apu | None:
    statement = select(Apu).where(Apu.id == apu_id)
    if not include_archived:
        statement = statement.where(Apu.archived_at.is_(None))
    return session.scalar(statement)


def get_apu_by_code(session: Session, code: str) -> Apu | None:
    return session.scalar(select(Apu).where(Apu.code == code))


def list_apus(session: Session, *, include_archived: bool = False) -> list[Apu]:
    statement = select(Apu)
    if not include_archived:
        statement = statement.where(Apu.archived_at.is_(None))
    return list(session.scalars(statement.order_by(Apu.name)).all())


def get_version(
    session: Session,
    apu_id: UUID,
    version_id: UUID,
    *,
    for_update: bool = False,
) -> ApuVersion | None:
    statement = select(ApuVersion).where(
        ApuVersion.id == version_id,
        ApuVersion.apu_id == apu_id,
    )
    if for_update:
        statement = statement.with_for_update()
    return session.scalar(statement)


def next_version_number(session: Session, apu_id: UUID) -> int:
    current = session.scalar(
        select(func.max(ApuVersion.version_number)).where(ApuVersion.apu_id == apu_id)
    )
    return (current or 0) + 1
