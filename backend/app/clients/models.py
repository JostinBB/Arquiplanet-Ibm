from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Integer, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.core.models import ArchiveMixin, Base, TimestampMixin


class Client(Base, TimestampMixin, ArchiveMixin):
    __tablename__ = "clients"
    __table_args__ = (
        CheckConstraint(
            "client_type IN ('person', 'company')",
            name="ck_clients_type",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    display_number: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    client_type: Mapped[str] = mapped_column(String(20), default="person")
    identification: Mapped[str | None] = mapped_column(String(30), unique=True)
    email: Mapped[str | None] = mapped_column(String(254))
    phone: Mapped[str | None] = mapped_column(String(40))
    address: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)
