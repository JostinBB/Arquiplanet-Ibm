from uuid import UUID

from pydantic import BaseModel, ConfigDict


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ProjectTypeRead(OrmSchema):
    id: UUID
    key: str
    name: str
    sort_order: int


class ProjectTemplateSectionRead(OrmSchema):
    id: UUID
    work_classification_id: UUID
    classification_key: str
    name: str
    sort_order: int


class ProjectTemplateRead(OrmSchema):
    id: UUID
    key: str
    name: str
    description: str
    project_type_id: UUID
    is_system: bool
    sections: list[ProjectTemplateSectionRead]
