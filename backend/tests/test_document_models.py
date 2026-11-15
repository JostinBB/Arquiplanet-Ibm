from __future__ import annotations

from datetime import date
from uuid import uuid4

import pytest
from sqlalchemy import delete, inspect, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.models import Base
from app.documents.models import (
    DocumentCategory,
    DocumentTag,
    ProjectDocument,
    ProjectDocumentRevision,
    ProjectDocumentTag,
    ProjectFolder,
)
from app.documents.seed import DOCUMENT_CATEGORIES, seed_document_categories
from app.locations.models import Canton
from app.projects.models import Project


DOCUMENT_TABLES = {
    "document_categories",
    "project_folders",
    "project_documents",
    "project_document_revisions",
    "document_tags",
    "project_document_tags",
}


def _project(session: Session, code: str = "PRJ-DOCS") -> Project:
    canton_id = session.scalar(select(Canton.id).where(Canton.name == "Cuenca"))
    project = Project(
        code=code,
        display_number=99,
        name="Obra documental",
        canton_id=canton_id,
        currency="USD",
        base_date=date(2026, 8, 9),
    )
    session.add(project)
    session.commit()
    return project


def _category(session: Session, key: str) -> DocumentCategory:
    return session.scalar(select(DocumentCategory).where(DocumentCategory.key == key))


def test_document_model_registry_contains_normalized_tables():
    assert DOCUMENT_TABLES <= set(Base.metadata.tables)
    tables = Base.metadata.tables

    assert set(tables["project_folders"].c.keys()) == {
        "id", "project_id", "category_id", "parent_id", "name",
        "normalized_name", "deleted_at", "purge_after", "row_version",
        "created_at", "updated_at",
    }
    assert set(tables["project_documents"].c.keys()) == {
        "id", "project_id", "category_id", "folder_id", "title",
        "normalized_title", "description", "deleted_at", "purge_after",
        "row_version", "created_at", "updated_at",
    }
    assert set(tables["project_document_revisions"].c.keys()) == {
        "id", "document_id", "revision_number", "original_filename",
        "safe_extension", "media_type", "storage_key", "size_bytes",
        "sha256", "note", "uploaded_by", "created_at",
    }
    assert set(tables["document_tags"].c.keys()) == {
        "id", "project_id", "name", "normalized_name", "created_at",
    }
    assert set(tables["project_document_tags"].c.keys()) == {
        "document_id", "tag_id", "project_id",
    }


def test_document_foreign_keys_have_deliberate_delete_actions():
    tables = Base.metadata.tables

    folder_fks = {
        tuple(fk.column_keys): (tuple(element.target_fullname for element in fk.elements), fk.ondelete)
        for fk in tables["project_folders"].foreign_key_constraints
    }
    assert folder_fks[("project_id",)] == (("projects.id",), "CASCADE")
    assert folder_fks[("category_id",)] == (("document_categories.id",), "RESTRICT")
    assert folder_fks[("parent_id", "project_id", "category_id")][1] == "RESTRICT"

    document_fks = {
        tuple(fk.column_keys): (tuple(element.target_fullname for element in fk.elements), fk.ondelete)
        for fk in tables["project_documents"].foreign_key_constraints
    }
    assert document_fks[("project_id",)] == (("projects.id",), "CASCADE")
    assert document_fks[("category_id",)] == (("document_categories.id",), "RESTRICT")
    assert document_fks[("folder_id", "project_id", "category_id")][1] == "RESTRICT"

    revision_fk = next(iter(tables["project_document_revisions"].foreign_key_constraints))
    assert revision_fk.ondelete == "CASCADE"
    bridge_actions = {
        next(iter(fk.elements)).target_fullname: fk.ondelete
        for fk in tables["project_document_tags"].foreign_key_constraints
    }
    assert bridge_actions == {
        "project_documents.id": "CASCADE",
        "document_tags.id": "CASCADE",
    }


def test_document_active_name_indexes_are_partial_and_cover_root_and_nested():
    tables = Base.metadata.tables
    folder_indexes = {index.name: index for index in tables["project_folders"].indexes}
    document_indexes = {index.name: index for index in tables["project_documents"].indexes}

    for indexes, names in (
        (
            folder_indexes,
            {"uq_project_folders_active_root_name", "uq_project_folders_active_nested_name"},
        ),
        (
            document_indexes,
            {"uq_project_documents_active_root_title", "uq_project_documents_active_nested_title"},
        ),
    ):
        assert names <= set(indexes)
        for name in names:
            assert indexes[name].unique is True
            assert indexes[name].dialect_options["postgresql"]["where"] is not None
            assert indexes[name].dialect_options["sqlite"]["where"] is not None


def test_document_category_seed_is_idempotent(session: Session):
    seed_document_categories(session)
    first = {
        category.key: category.id
        for category in session.scalars(select(DocumentCategory)).all()
    }
    seed_document_categories(session)
    second = {
        category.key: category.id
        for category in session.scalars(select(DocumentCategory)).all()
    }

    assert list(DOCUMENT_CATEGORIES) == [
        "cad", "bim", "costs", "reports", "legal", "survey", "media",
        "schedule", "deliverables", "other",
    ]
    assert first == second
    assert set(first) == set(DOCUMENT_CATEGORIES)


def test_database_rejects_duplicate_active_root_folder_name(session: Session):
    project = _project(session)
    category = _category(session, "cad")
    session.add(
        ProjectFolder(
            project_id=project.id,
            category_id=category.id,
            name="Diseño",
            normalized_name="diseño",
        )
    )
    session.commit()
    session.add(
        ProjectFolder(
            project_id=project.id,
            category_id=category.id,
            name="DISEÑO",
            normalized_name="diseño",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_database_rejects_folder_from_another_category_as_parent(session: Session):
    project = _project(session)
    cad = _category(session, "cad")
    bim = _category(session, "bim")
    parent = ProjectFolder(
        project_id=project.id,
        category_id=cad.id,
        name="Planos",
        normalized_name="planos",
    )
    session.add(parent)
    session.commit()
    session.add(
        ProjectFolder(
            project_id=project.id,
            category_id=bim.id,
            parent_id=parent.id,
            name="Modelos",
            normalized_name="modelos",
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_document_revision_constraints_reject_duplicate_content(session: Session):
    project = _project(session)
    category = _category(session, "cad")
    document = ProjectDocument(
        project_id=project.id,
        category_id=category.id,
        title="Planta baja.dwg",
        normalized_title="planta baja.dwg",
    )
    session.add(document)
    session.flush()
    digest = "a" * 64
    session.add(
        ProjectDocumentRevision(
            document_id=document.id,
            revision_number=1,
            original_filename="Planta baja.dwg",
            safe_extension=".dwg",
            media_type="application/octet-stream",
            storage_key=f"objects/{project.id}/{document.id}/{uuid4()}",
            size_bytes=12,
            sha256=digest,
        )
    )
    session.commit()
    session.add(
        ProjectDocumentRevision(
            document_id=document.id,
            revision_number=2,
            original_filename="Planta baja.dwg",
            safe_extension=".dwg",
            media_type="application/octet-stream",
            storage_key=f"objects/{project.id}/{document.id}/{uuid4()}",
            size_bytes=12,
            sha256=digest,
        )
    )

    with pytest.raises(IntegrityError):
        session.commit()
    session.rollback()


def test_project_delete_cascades_document_graph_but_keeps_categories(session: Session):
    project = _project(session)
    category = _category(session, "reports")
    document = ProjectDocument(
        project_id=project.id,
        category_id=category.id,
        title="Informe.pdf",
        normalized_title="informe.pdf",
    )
    tag = DocumentTag(project_id=project.id, name="Municipio", normalized_name="municipio")
    session.add_all((document, tag))
    session.flush()
    revision = ProjectDocumentRevision(
        document_id=document.id,
        revision_number=1,
        original_filename="Informe.pdf",
        safe_extension=".pdf",
        media_type="application/pdf",
        storage_key=f"objects/{project.id}/{document.id}/{uuid4()}",
        size_bytes=8,
        sha256="b" * 64,
    )
    session.add_all(
        (
            revision,
            ProjectDocumentTag(
                document_id=document.id,
                tag_id=tag.id,
                project_id=project.id,
            ),
        )
    )
    session.commit()
    document_id = document.id
    revision_id = revision.id
    tag_id = tag.id
    category_id = category.id

    session.execute(delete(Project).where(Project.id == project.id))
    session.commit()
    session.expire_all()

    assert session.get(ProjectDocument, document_id) is None
    assert session.get(ProjectDocumentRevision, revision_id) is None
    assert session.get(DocumentTag, tag_id) is None
    assert session.get(DocumentCategory, category_id) is not None
