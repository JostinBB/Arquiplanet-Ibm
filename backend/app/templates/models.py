from uuid import UUID, uuid4

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.models import Base, TimestampMixin


class ProjectType(Base, TimestampMixin):
    __tablename__ = "project_types"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    key: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(120))
    sort_order: Mapped[int] = mapped_column(Integer, unique=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)


class ProjectTemplate(Base, TimestampMixin):
    __tablename__ = "project_templates"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text)
    project_type_id: Mapped[UUID] = mapped_column(
        ForeignKey("project_types.id", ondelete="RESTRICT"),
        index=True,
    )
    is_system: Mapped[bool] = mapped_column(Boolean, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    project_type: Mapped[ProjectType] = relationship(lazy="joined")
    sections: Mapped[list["ProjectTemplateSection"]] = relationship(
        cascade="all, delete-orphan",
        order_by="ProjectTemplateSection.sort_order",
        lazy="selectin",
    )


class ProjectTemplateSection(Base):
    __tablename__ = "project_template_sections"
    __table_args__ = (
        UniqueConstraint(
            "template_id",
            "work_classification_id",
            name="uq_template_classification",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    template_id: Mapped[UUID] = mapped_column(
        ForeignKey("project_templates.id", ondelete="CASCADE"),
        index=True,
    )
    work_classification_id: Mapped[UUID] = mapped_column(
        ForeignKey("work_classifications.id", ondelete="RESTRICT"),
        index=True,
    )
    name_override: Mapped[str | None] = mapped_column(String(255))
    sort_order: Mapped[int] = mapped_column(Integer)
    classification_ref: Mapped["WorkClassification"] = relationship(lazy="joined")

    @property
    def classification_key(self) -> str:
        return self.classification_ref.key

    @property
    def name(self) -> str:
        return self.name_override or self.classification_ref.name


from app.core.catalog_models import WorkClassification  # noqa: E402
