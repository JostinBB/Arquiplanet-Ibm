from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.projects.models import Project, Unit


def get_project(
    session: Session,
    project_id: UUID,
    *,
    include_archived: bool = False,
    for_update: bool = False,
) -> Project | None:
    statement = select(Project).where(Project.id == project_id)
    if not include_archived:
        statement = statement.where(Project.archived_at.is_(None))
    if for_update:
        statement = statement.with_for_update(of=Project).execution_options(
            populate_existing=True
        )
    return session.scalar(statement)


def get_project_by_code(session: Session, code: str) -> Project | None:
    return session.scalar(select(Project).where(Project.code == code))


def list_projects(session: Session, *, include_archived: bool = False) -> list[Project]:
    statement = select(Project)
    if not include_archived:
        statement = statement.where(Project.archived_at.is_(None))
    return list(session.scalars(statement.order_by(Project.name)).all())


def get_unit(session: Session, unit_id: UUID) -> Unit | None:
    return session.get(Unit, unit_id)


def get_unit_by_code(session: Session, code: str) -> Unit | None:
    return session.scalar(select(Unit).where(Unit.code == code))


def list_units(session: Session) -> list[Unit]:
    return list(
        session.scalars(
            select(Unit).where(Unit.archived_at.is_(None)).order_by(Unit.name)
        ).all()
    )
