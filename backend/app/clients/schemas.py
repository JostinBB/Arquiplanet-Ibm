from datetime import datetime
import re
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class OrmSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class ClientCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    client_type: Literal["person", "company"] = "person"
    identification: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = None
    notes: str | None = None

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Escribe el nombre del cliente.")
        return normalized

    @field_validator("identification", "phone")
    @classmethod
    def normalize_short_text(cls, value: str | None) -> str | None:
        normalized = value.strip() if value else None
        return normalized or None

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        normalized = value.strip().casefold() if value else None
        if normalized and not EMAIL_PATTERN.fullmatch(normalized):
            raise ValueError("Escribe un correo electrónico válido.")
        return normalized


class ClientUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    client_type: Literal["person", "company"] | None = None
    identification: str | None = Field(default=None, max_length=30)
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    address: str | None = None
    notes: str | None = None

    @field_validator("name", "client_type", mode="before")
    @classmethod
    def required_fields_cannot_be_null(cls, value):
        if value is None:
            raise ValueError("Este campo no puede ser nulo.")
        return value

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("Escribe el nombre del cliente.")
        return normalized

    @field_validator("identification", "phone")
    @classmethod
    def normalize_short_text(cls, value: str | None) -> str | None:
        normalized = value.strip() if value else None
        return normalized or None

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        normalized = value.strip().casefold() if value else None
        if normalized and not EMAIL_PATTERN.fullmatch(normalized):
            raise ValueError("Escribe un correo electrónico válido.")
        return normalized


class ClientRead(OrmSchema):
    id: UUID
    display_number: int
    name: str
    client_type: str
    identification: str | None
    email: str | None
    phone: str | None
    address: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    archived_at: datetime | None


class ClientSummary(OrmSchema):
    id: UUID
    display_number: int
    name: str
    client_type: str
