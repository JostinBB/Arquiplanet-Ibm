from uuid import UUID

from pydantic import BaseModel, ConfigDict


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CantonRead(OrmSchema):
    id: UUID
    province_id: UUID
    name: str


class ParishRead(OrmSchema):
    id: UUID
    canton_id: UUID
    name: str
