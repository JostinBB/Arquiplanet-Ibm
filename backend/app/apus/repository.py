from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.apus.models import Apu, ApuVersion


def get_apu(
    session: Session,
    apu_id: UUID,
    *,
    include_archived: bool = False,
    for_update: bool = False,
) -> Apu | None:
    statement = select(Apu).where(Apu.id == apu_id)
    if not include_archived:
        statement = statement.where(Apu.archived_at.is_(None))
    if for_update:
        statement = statement.with_for_update()
    return session.scalar(statement)


def get_apu_by_code(session: Session, code: str) -> Apu | None:
    return session.scalar(select(Apu).where(Apu.code == code))


def list_apus(
    session: Session,
    *,
    include_archived: bool = False,
    scope: str | None = None,
    project_id: UUID | None = None,
    classification: str | None = None,
    status: str | None = None,
    query: str | None = None,
) -> list[Apu]:
    statement = select(Apu)
    if not include_archived:
        statement = statement.where(Apu.archived_at.is_(None))
    if scope:
        statement = statement.where(Apu.scope == scope)
    if project_id:
        statement = statement.where(Apu.project_id == project_id)
    if classification:
        statement = statement.where(Apu.classification == classification)
    if status:
        statement = statement.where(Apu.status == status)
    if query and query.strip():
        term = f"%{query.strip()}%"
        statement = statement.where(or_(Apu.name.ilike(term), Apu.code.ilike(term)))
    return list(session.scalars(statement.order_by(Apu.classification, Apu.name)).all())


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


def has_draft_version(
    session: Session,
    apu_id: UUID,
    *,
    exclude_version_id: UUID | None = None,
) -> bool:
    statement = select(ApuVersion.id).where(
        ApuVersion.apu_id == apu_id,
        ApuVersion.status == "draft",
    )
    if exclude_version_id is not None:
        statement = statement.where(ApuVersion.id != exclude_version_id)
    return session.scalar(statement.limit(1)) is not None


def latest_published_version(session: Session, apu_id: UUID) -> ApuVersion | None:
    return session.scalar(
        select(ApuVersion)
        .where(ApuVersion.apu_id == apu_id, ApuVersion.status == "published")
        .order_by(ApuVersion.version_number.desc())
    )
