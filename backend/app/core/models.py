from datetime import datetime, timezone
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, JSON, Numeric, String, Text, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


TECHNICAL_NUMERIC = Numeric(18, 6)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class CodeCounter(Base):
    __tablename__ = "code_counters"

    namespace: Mapped[str] = mapped_column(String(80), primary_key=True)
    next_value: Mapped[int] = mapped_column(Integer, nullable=False, default=1)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utcnow,
        onupdate=utcnow,
    )


class ArchiveMixin:
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class VersionMixin:
    row_version: Mapped[int] = mapped_column(Integer, default=1)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor: Mapped[str] = mapped_column(String(100), default="local-admin")
    entity_type: Mapped[str] = mapped_column(String(80), index=True)
    entity_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    action: Mapped[str] = mapped_column(String(40), index=True)
    before_values: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    after_values: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    reason: Mapped[str | None] = mapped_column(Text)
    correlation_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ExternalReference(Base, TimestampMixin):
    __tablename__ = "external_references"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    entity_type: Mapped[str] = mapped_column(String(80), index=True)
    entity_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    system: Mapped[str] = mapped_column(String(80))
    system_version: Mapped[str | None] = mapped_column(String(80))
    external_id: Mapped[str] = mapped_column(String(255), index=True)
    scope_id: Mapped[str | None] = mapped_column(String(255))
    uri: Mapped[str | None] = mapped_column(Text)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSON)


class ClassificationReference(Base, TimestampMixin):
    __tablename__ = "classification_references"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    entity_type: Mapped[str] = mapped_column(String(80), index=True)
    entity_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    system: Mapped[str] = mapped_column(String(120))
    publisher: Mapped[str | None] = mapped_column(String(120))
    edition: Mapped[str | None] = mapped_column(String(80))
    code: Mapped[str] = mapped_column(String(120), index=True)
    name: Mapped[str | None] = mapped_column(String(255))
    concept_uri: Mapped[str | None] = mapped_column(Text)
    schema_uri: Mapped[str | None] = mapped_column(Text)


class QuantityMeasurement(Base, TimestampMixin):
    __tablename__ = "quantity_measurements"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    entity_type: Mapped[str] = mapped_column(String(80), index=True)
    entity_id: Mapped[UUID] = mapped_column(Uuid, index=True)
    value: Mapped[Decimal] = mapped_column(TECHNICAL_NUMERIC)
    unit_id: Mapped[UUID] = mapped_column(ForeignKey("units.id", ondelete="RESTRICT"))
    measurement_type: Mapped[str] = mapped_column(String(40))
    gross_net: Mapped[str] = mapped_column(String(20), default="net")
    method: Mapped[str | None] = mapped_column(String(120))
    origin: Mapped[str] = mapped_column(String(40), default="manual")
    revision: Mapped[str | None] = mapped_column(String(80))
    author: Mapped[str] = mapped_column(String(100), default="local-admin")
    is_override: Mapped[bool] = mapped_column(Boolean, default=False)


# Register every domain model on Base.metadata for migrations and test setup.
from app.core import catalog_models as catalog_models  # noqa: E402,F401
from app.locations import models as location_models  # noqa: E402,F401
from app.clients import models as client_models  # noqa: E402,F401
from app.templates import models as template_models  # noqa: E402,F401
from app.apus import models as apu_models  # noqa: E402,F401
from app.budgets import models as budget_models  # noqa: E402,F401
from app.projects import models as project_models  # noqa: E402,F401
from app.resources import models as resource_models  # noqa: E402,F401
from app.inventory import models as inventory_models  # noqa: E402,F401
from app.schedules import models as schedule_models  # noqa: E402,F401
from app.execution import models as execution_models  # noqa: E402,F401
from app.documents import models as document_models  # noqa: E402,F401
