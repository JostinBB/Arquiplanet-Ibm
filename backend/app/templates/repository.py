from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.templates.models import ProjectTemplate, ProjectType


def list_project_types(session: Session) -> list[ProjectType]:
    return list(
        session.scalars(
            select(ProjectType)
            .where(ProjectType.is_active.is_(True))
            .order_by(ProjectType.sort_order, ProjectType.id)
        ).all()
    )


def get_project_type(session: Session, project_type_id: UUID) -> ProjectType | None:
    return session.scalar(
        select(ProjectType).where(
            ProjectType.id == project_type_id,
            ProjectType.is_active.is_(True),
        )
    )


def list_templates(
    session: Session,
    *,
    project_type_id: UUID | None = None,
) -> list[ProjectTemplate]:
    statement = (
        select(ProjectTemplate)
        .options(selectinload(ProjectTemplate.sections))
        .where(ProjectTemplate.is_active.is_(True))
    )
    if project_type_id is not None:
        statement = statement.where(
            ProjectTemplate.project_type_id == project_type_id
        )
    return list(
        session.scalars(
            statement.order_by(ProjectTemplate.name, ProjectTemplate.id)
        )
        .unique()
        .all()
    )


def get_template(session: Session, template_id: UUID) -> ProjectTemplate | None:
    return session.scalar(
        select(ProjectTemplate)
        .options(selectinload(ProjectTemplate.sections))
        .where(
            ProjectTemplate.id == template_id,
            ProjectTemplate.is_active.is_(True),
        )
    )
