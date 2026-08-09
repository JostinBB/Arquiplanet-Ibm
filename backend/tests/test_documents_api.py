from __future__ import annotations

from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.documents.models import (
    DocumentCategory,
    ProjectDocument,
    ProjectDocumentRevision,
)
from app.locations.models import Canton
from app.projects.models import Project


def _project(session: Session, *, code: str, archived: bool = False) -> Project:
    canton_id = session.scalar(select(Canton.id).where(Canton.name == "Cuenca"))
    project = Project(
        code=code,
        display_number=int(code.rsplit("-", 1)[-1]),
        name=f"Obra {code}",
        canton_id=canton_id,
        currency="USD",
        base_date=date(2026, 8, 9),
        archived_at=datetime.now(timezone.utc) if archived else None,
    )
    session.add(project)
    session.commit()
    return project


def _category(session: Session, key: str) -> DocumentCategory:
    return session.scalar(select(DocumentCategory).where(DocumentCategory.key == key))


def _create_folder(client, project_id: UUID, category_id: UUID, name: str, parent_id=None):
    return client.post(
        f"/api/v1/projects/{project_id}/documents/folders",
        json={"category_id": str(category_id), "parent_id": str(parent_id) if parent_id else None, "name": name},
    )


def test_categories_are_project_scoped_and_include_counts(client, session: Session):
    project = _project(session, code="DOC-1")

    response = client.get(f"/api/v1/projects/{project.id}/documents/categories")

    assert response.status_code == 200
    categories = response.json()
    assert [category["key"] for category in categories] == [
        "cad", "bim", "costs", "reports", "legal", "survey", "media",
        "schedule", "deliverables", "other",
    ]
    assert all(category["folder_count"] == 0 for category in categories)
    assert all(category["document_count"] == 0 for category in categories)
    assert all("storage_key" not in category for category in categories)


def test_creates_and_lists_only_immediate_folders_without_internal_codes(client, session: Session):
    project = _project(session, code="DOC-2")
    category = _category(session, "cad")
    root = _create_folder(client, project.id, category.id, "Diseño")
    assert root.status_code == 201
    child = _create_folder(client, project.id, category.id, "Entregables", root.json()["id"])
    assert child.status_code == 201

    roots = client.get(
        f"/api/v1/projects/{project.id}/documents/folders",
        params={"category_id": str(category.id)},
    )
    children = client.get(
        f"/api/v1/projects/{project.id}/documents/folders",
        params={"category_id": str(category.id), "parent_id": root.json()["id"]},
    )

    assert [folder["name"] for folder in roots.json()] == ["Diseño"]
    assert [folder["name"] for folder in children.json()] == ["Entregables"]
    assert roots.json()[0]["row_version"] == 1
    assert "code" not in roots.json()[0]
    assert "normalized_name" not in roots.json()[0]


def test_folder_ids_from_another_project_are_not_disclosed(client, session: Session):
    first = _project(session, code="DOC-3")
    second = _project(session, code="DOC-4")
    category = _category(session, "cad")
    foreign = _create_folder(client, second.id, category.id, "Privado").json()

    response = client.patch(
        f"/api/v1/projects/{first.id}/documents/folders/{foreign['id']}",
        json={"name": "Robado", "row_version": foreign["row_version"]},
    )

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "DOCUMENT_FOLDER_NOT_FOUND"
    assert "Privado" not in response.text


def test_duplicate_normalized_folder_name_has_stable_error(client, session: Session):
    project = _project(session, code="DOC-5")
    category = _category(session, "cad")
    assert _create_folder(client, project.id, category.id, "Diseño final").status_code == 201

    response = _create_folder(client, project.id, category.id, "  DISEÑO   FINAL ")

    assert response.status_code == 409
    assert response.json()["error"] == {
        "code": "DOCUMENT_FOLDER_NAME_EXISTS",
        "message": "Ya existe una carpeta con este nombre.",
        "field": "name",
        "correlation_id": response.headers["x-correlation-id"],
    }


def test_updates_folder_with_version_and_rejects_cycles(client, session: Session):
    project = _project(session, code="DOC-6")
    category = _category(session, "cad")
    parent = _create_folder(client, project.id, category.id, "Planos").json()
    child = _create_folder(client, project.id, category.id, "Detalles", parent["id"]).json()

    cycle = client.patch(
        f"/api/v1/projects/{project.id}/documents/folders/{parent['id']}",
        json={"parent_id": child["id"], "row_version": parent["row_version"]},
    )
    assert cycle.status_code == 409
    assert cycle.json()["error"]["code"] == "DOCUMENT_FOLDER_CYCLE"

    updated = client.patch(
        f"/api/v1/projects/{project.id}/documents/folders/{child['id']}",
        json={"name": "Detalles aprobados", "parent_id": None, "row_version": child["row_version"]},
    )
    assert updated.status_code == 200
    assert updated.json()["name"] == "Detalles aprobados"
    assert updated.json()["parent_id"] is None
    assert updated.json()["row_version"] == 2

    stale = client.patch(
        f"/api/v1/projects/{project.id}/documents/folders/{child['id']}",
        json={"name": "Nombre viejo", "row_version": child["row_version"]},
    )
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "DOCUMENT_VERSION_CONFLICT"


def test_folder_patch_requires_an_actual_change(client, session: Session):
    project = _project(session, code="DOC-9")
    category = _category(session, "cad")
    folder = _create_folder(client, project.id, category.id, "Planos").json()

    response = client.patch(
        f"/api/v1/projects/{project.id}/documents/folders/{folder['id']}",
        json={"row_version": folder["row_version"]},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_archived_project_is_read_only_but_folders_remain_visible(client, session: Session):
    project = _project(session, code="DOC-7")
    category = _category(session, "cad")
    assert _create_folder(client, project.id, category.id, "Conservado").status_code == 201
    project.archived_at = datetime.now(timezone.utc)
    session.commit()

    visible = client.get(
        f"/api/v1/projects/{project.id}/documents/folders",
        params={"category_id": str(category.id)},
    )
    blocked = _create_folder(client, project.id, category.id, "Nuevo")

    assert visible.status_code == 200
    assert [folder["name"] for folder in visible.json()] == ["Conservado"]
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "PROJECT_ARCHIVED_READ_ONLY"


def test_items_are_paginated_searchable_and_never_expose_storage_keys(client, session: Session):
    project = _project(session, code="DOC-8")
    category = _category(session, "reports")
    folder = _create_folder(client, project.id, category.id, "Informes").json()
    document = ProjectDocument(
        project_id=project.id,
        category_id=category.id,
        title="Memoria estructural.pdf",
        normalized_title="memoria estructural.pdf",
        description="Cálculo principal",
    )
    session.add(document)
    session.flush()
    revision = ProjectDocumentRevision(
        document_id=document.id,
        revision_number=1,
        original_filename=document.title,
        safe_extension=".pdf",
        media_type="application/pdf",
        storage_key=f"objects/{project.id}/{document.id}/{uuid4()}",
        size_bytes=1234,
        sha256="c" * 64,
    )
    session.add(revision)
    session.commit()

    response = client.get(
        f"/api/v1/projects/{project.id}/documents/items",
        params={"category_id": str(category.id), "q": "memoria", "limit": 10, "offset": 0},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["limit"] == 10
    assert payload["offset"] == 0
    item = payload["items"][0]
    assert item["kind"] == "document"
    assert item["document"]["title"] == "Memoria estructural.pdf"
    assert item["document"]["current_revision"]["revision_number"] == 1
    assert item["document"]["current_revision"]["preview_kind"] == "pdf"
    assert "storage_key" not in response.text


def test_items_support_explicit_descending_name_sort(client, session: Session):
    project = _project(session, code="DOC-10")
    category = _category(session, "cad")
    assert _create_folder(client, project.id, category.id, "A planos").status_code == 201
    assert _create_folder(client, project.id, category.id, "Z detalles").status_code == 201

    response = client.get(
        f"/api/v1/projects/{project.id}/documents/items",
        params={"category_id": str(category.id), "sort": "name_desc"},
    )

    assert response.status_code == 200
    assert [item["folder"]["name"] for item in response.json()["items"]] == [
        "Z detalles", "A planos",
    ]


def test_unknown_project_returns_404_for_every_document_navigation_route(client):
    missing = uuid4()

    categories = client.get(f"/api/v1/projects/{missing}/documents/categories")
    folders = client.get(
        f"/api/v1/projects/{missing}/documents/folders",
        params={"category_id": str(uuid4())},
    )
    items = client.get(
        f"/api/v1/projects/{missing}/documents/items",
        params={"category_id": str(uuid4())},
    )

    assert {categories.status_code, folders.status_code, items.status_code} == {404}
    assert categories.json()["error"]["code"] == "PROJECT_NOT_FOUND"
