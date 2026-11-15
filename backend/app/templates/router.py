from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_session
from app.templates import repository, service
from app.templates.schemas import ProjectTemplateRead, ProjectTypeRead


router = APIRouter(tags=["project templates"])
SessionDependency = Annotated[Session, Depends(get_session)]


@router.get("/project-types", response_model=list[ProjectTypeRead])
def list_project_types(session: SessionDependency):
    return repository.list_project_types(session)


@router.get("/project-templates", response_model=list[ProjectTemplateRead])
def list_project_templates(
    session: SessionDependency,
    project_type_id: Annotated[UUID | None, Query()] = None,
):
    return service.list_templates(session, project_type_id=project_type_id)


@router.get(
    "/project-templates/{template_id}", response_model=ProjectTemplateRead
)
def get_project_template(template_id: UUID, session: SessionDependency):
    return service.require_template(session, template_id)
