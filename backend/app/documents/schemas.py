from __future__ import annotations

import re
import unicodedata
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_validator

from app.documents.security import normalized_name_key


_SPACE = re.compile(r"\s+")


class StrictSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OrmSchema(StrictSchema):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


def normalize_folder_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value)
    if any(unicodedata.category(character) == "Cc" for character in normalized):
        raise ValueError("El nombre contiene caracteres no permitidos.")
    if "/" in normalized or "\\" in normalized:
        raise ValueError("El nombre no puede contener separadores de ruta.")
    normalized = _SPACE.sub(" ", normalized).strip()
    if normalized in {"", ".", ".."}:
        raise ValueError("El nombre de la carpeta es obligatorio.")
    if len(normalized) > 255:
        raise ValueError("El nombre de la carpeta es demasiado largo.")
    return normalized


class DocumentCategoryRead(OrmSchema):
    id: UUID
    key: str
    name: str
    description: str
    sort_order: int
    folder_count: int
    document_count: int


class ProjectFolderCreate(StrictSchema):
    category_id: UUID
    parent_id: UUID | None = None
    name: str = Field(min_length=1, max_length=255)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return normalize_folder_name(value)


class ProjectFolderUpdate(StrictSchema):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    parent_id: UUID | None = None
    row_version: StrictInt = Field(ge=1)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str | None) -> str | None:
        if value is None:
            raise ValueError("El nombre no puede ser nulo.")
        return normalize_folder_name(value)

    @model_validator(mode="after")
    def require_change(self):
        if not ({"name", "parent_id"} & self.model_fields_set):
            raise ValueError("Envía un cambio de nombre o ubicación.")
        return self


class ProjectFolderRead(OrmSchema):
    id: UUID
    project_id: UUID
    category_id: UUID
    parent_id: UUID | None
    name: str
    deleted_at: datetime | None
    purge_after: datetime | None
    row_version: int
    created_at: datetime
    updated_at: datetime


class DocumentTagRead(OrmSchema):
    id: UUID
    name: str


class DocumentRevisionRead(OrmSchema):
    id: UUID
    revision_number: int
    original_filename: str
    safe_extension: str
    media_type: str
    size_bytes: int
    sha256: str
    note: str | None
    uploaded_by: str
    created_at: datetime
    preview_kind: Literal["pdf", "image", "text"] | None


class ProjectDocumentRead(StrictSchema):
    id: UUID
    project_id: UUID
    category_id: UUID
    folder_id: UUID | None
    title: str
    description: str | None
    deleted_at: datetime | None
    purge_after: datetime | None
    row_version: int
    created_at: datetime
    updated_at: datetime
    category: DocumentCategoryRead
    current_revision: DocumentRevisionRead
    revision_count: int
    tags: list[DocumentTagRead]


class DocumentItemRead(StrictSchema):
    kind: Literal["folder", "document"]
    folder: ProjectFolderRead | None = None
    document: ProjectDocumentRead | None = None


class ProjectStorageSummary(StrictSchema):
    used_bytes: int
    document_count: int
    deleted_count: int


class DocumentItemPage(StrictSchema):
    items: list[DocumentItemRead]
    total: int
    limit: int
    offset: int
    storage: ProjectStorageSummary


class DocumentUploadRead(StrictSchema):
    document: ProjectDocumentRead
    revision: DocumentRevisionRead
    is_new_document: bool
    created_revision: bool
    storage: ProjectStorageSummary


class DocumentArchiveSelection(StrictSchema):
    document_ids: list[UUID] = Field(default_factory=list, max_length=2_000)
    folder_ids: list[UUID] = Field(default_factory=list, max_length=2_000)
    include_history: bool = False


def folder_name_key(value: str) -> str:
    normalized = normalize_folder_name(value)
    return unicodedata.normalize("NFKC", normalized).casefold()


def document_title_key(value: str) -> str:
    return normalized_name_key(value)
