from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    Uuid,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import ArchiveMixin, Base, TimestampMixin, VersionMixin


class Warehouse(Base, TimestampMixin, ArchiveMixin, VersionMixin):
    __tablename__ = "warehouses"
    __table_args__ = (
        UniqueConstraint("canton_id", "parish_id", "name", name="uq_warehouses_location_name"),
        Index(
            "uq_warehouses_canton_name_without_parish",
            "canton_id",
            "name",
            unique=True,
            postgresql_where=text("parish_id IS NULL"),
            sqlite_where=text("parish_id IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, index=True)
    code: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(255))
    canton_id: Mapped[UUID] = mapped_column(ForeignKey("cantons.id", ondelete="RESTRICT"), index=True)
    parish_id: Mapped[UUID | None] = mapped_column(ForeignKey("parishes.id", ondelete="RESTRICT"), index=True)
    address: Mapped[str | None] = mapped_column(Text)


class WarehouseProject(Base):
    __tablename__ = "warehouse_projects"
    __table_args__ = (
        Index(
            "uq_warehouse_projects_default_project",
            "project_id",
            unique=True,
            postgresql_where=text("is_default"),
            sqlite_where=text("is_default = 1"),
        ),
    )

    warehouse_id: Mapped[UUID] = mapped_column(
        ForeignKey("warehouses.id", ondelete="CASCADE"), primary_key=True
    )
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)


class InventoryDocument(Base, TimestampMixin, VersionMixin):
    __tablename__ = "inventory_documents"
    __table_args__ = (
        CheckConstraint(
            "document_type IN ('receipt', 'transfer', 'consumption', 'return', "
            "'adjustment_in', 'adjustment_out', 'reversal')",
            name="ck_inventory_documents_type",
        ),
        CheckConstraint(
            "status IN ('draft', 'posted', 'reversed')",
            name="ck_inventory_documents_status",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, index=True)
    document_type: Mapped[str] = mapped_column(String(30), index=True)
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    project_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), index=True
    )
    occurred_on: Mapped[date] = mapped_column(Date)
    reference: Mapped[str | None] = mapped_column(String(255))
    responsible: Mapped[str] = mapped_column(String(255))
    reason: Mapped[str | None] = mapped_column(Text)
    reverses_document_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("inventory_documents.id", ondelete="RESTRICT")
    )
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InventoryMovement(Base, TimestampMixin):
    __tablename__ = "inventory_movements"
    __table_args__ = (
        CheckConstraint("quantity_delta != 0", name="ck_inventory_movements_quantity_nonzero"),
        CheckConstraint(
            "unit_cost_cents IS NULL OR unit_cost_cents >= 0",
            name="ck_inventory_movements_unit_cost_nonnegative",
        ),
        CheckConstraint(
            "total_cost_cents IS NULL OR total_cost_cents >= 0",
            name="ck_inventory_movements_total_cost_nonnegative",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        ForeignKey("inventory_documents.id", ondelete="CASCADE"), index=True
    )
    warehouse_id: Mapped[UUID] = mapped_column(
        ForeignKey("warehouses.id", ondelete="RESTRICT"), index=True
    )
    resource_id: Mapped[UUID] = mapped_column(
        ForeignKey("resources.id", ondelete="RESTRICT"), index=True
    )
    budget_item_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("budget_items.id", ondelete="SET NULL"), index=True
    )
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit_cost_cents: Mapped[int | None] = mapped_column(BigInteger)
    total_cost_cents: Mapped[int | None] = mapped_column(BigInteger)
    notes: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
