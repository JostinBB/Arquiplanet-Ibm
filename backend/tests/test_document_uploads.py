from __future__ import annotations

from datetime import date
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.documents.dependencies import get_document_storage
from app.documents.models import DocumentCategory, ProjectDocument, ProjectDocumentRevision
from app.documents.storage import LocalDocumentStorage
from app.locations.models import Canton
from app.projects.models import Project


@pytest.fixture
def vault_client(client: TestClient, tmp_path: Path, request):
    storage = LocalDocumentStorage(
        tmp_path.parent / f"v{abs(hash(request.node.nodeid)) & 0xFFFF:x}"
    )
    client.app.dependency_overrides[get_document_storage] = lambda: storage
    yield client, storage
    client.app.dependency_overrides.pop(get_document_storage, None)


def _project(session: Session, code: str) -> Project:
    canton_id = session.scalar(select(Canton.id).where(Canton.name == "Cuenca"))
    project = Project(
        code=code,
        display_number=80,
        name="Obra con archivos",
        canton_id=canton_id,
        currency="USD",
        base_date=date(2026, 8, 9),
    )
    session.add(project)
    session.commit()
    return project


def _category(session: Session, key: str = "reports") -> DocumentCategory:
    return session.scalar(select(DocumentCategory).where(DocumentCategory.key == key))


def _upload(client, project_id, category_id, name, content, media_type="application/pdf"):
    return client.post(
        f"/api/v1/projects/{project_id}/documents/upload",
        data={"category_id": str(category_id)},
        files={"file": (name, content, media_type)},
    )


def test_upload_creates_document_and_immutable_revision(vault_client, session: Session):
    client, storage = vault_client
    project = _project(session, "UP-1")
    category = _category(session)
    payload = b"%PDF-1.7\nfirst"

    response = _upload(client, project.id, category.id, "Memoria.pdf", payload)

    assert response.status_code == 201
    body = response.json()
    assert body["is_new_document"] is True
    assert body["created_revision"] is True
    assert body["revision"]["revision_number"] == 1
    assert body["revision"]["preview_kind"] == "pdf"
    assert "storage_key" not in response.text
    revision = session.get(ProjectDocumentRevision, UUID(body["revision"]["id"]))
    assert storage.exists(revision.storage_key)
    with storage.open(revision.storage_key) as stream:
        assert stream.read() == payload


def test_same_name_creates_revision_but_identical_content_does_not(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "UP-2")
    category = _category(session)
    first = _upload(client, project.id, category.id, "Informe.pdf", b"%PDF-1.7\none")
    duplicate = _upload(client, project.id, category.id, "  INFORME.PDF ", b"%PDF-1.7\none")
    second = _upload(client, project.id, category.id, "informe.pdf", b"%PDF-1.7\ntwo")

    assert first.status_code == duplicate.status_code == second.status_code == 201
    assert duplicate.json()["created_revision"] is False
    assert duplicate.json()["revision"]["revision_number"] == 1
    assert second.json()["is_new_document"] is False
    assert second.json()["revision"]["revision_number"] == 2
    assert session.scalar(select(func.count(ProjectDocument.id))) == 1
    assert session.scalar(select(func.count(ProjectDocumentRevision.id))) == 2


def test_reuploading_an_older_revision_is_rejected_without_orphan(vault_client, session: Session):
    client, storage = vault_client
    project = _project(session, "UP-7")
    category = _category(session)
    first_payload = b"%PDF-1.7\nold"
    _upload(client, project.id, category.id, "Historia.pdf", first_payload)
    _upload(client, project.id, category.id, "Historia.pdf", b"%PDF-1.7\ncurrent")

    response = _upload(client, project.id, category.id, "Historia.pdf", first_payload)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DOCUMENT_REVISION_DUPLICATE"
    assert session.scalar(select(func.count(ProjectDocumentRevision.id))) == 2
    assert len([path for path in (storage.root / "objects").rglob("*") if path.is_file()]) == 2


def test_detail_history_and_download_keep_exact_bytes(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "UP-3")
    category = _category(session)
    first_payload = b"%PDF-1.7\nrevision-one"
    first = _upload(client, project.id, category.id, "Calculo.pdf", first_payload).json()
    second = _upload(client, project.id, category.id, "Calculo.pdf", b"%PDF-1.7\nrevision-two").json()
    document_id = first["document"]["id"]

    detail = client.get(f"/api/v1/projects/{project.id}/documents/documents/{document_id}")
    history = client.get(f"/api/v1/projects/{project.id}/documents/documents/{document_id}/revisions")
    old = client.get(
        f"/api/v1/projects/{project.id}/documents/documents/{document_id}/revisions/{first['revision']['id']}/download"
    )
    current = client.get(f"/api/v1/projects/{project.id}/documents/documents/{document_id}/download")

    assert detail.status_code == history.status_code == old.status_code == current.status_code == 200
    assert detail.json()["current_revision"]["revision_number"] == 2
    assert [revision["revision_number"] for revision in history.json()] == [2, 1]
    assert old.content == first_payload
    assert current.content == b"%PDF-1.7\nrevision-two"
    assert "filename*=UTF-8''Calculo.pdf" in old.headers["content-disposition"]


def test_safe_preview_and_technical_download_policy(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "UP-4")
    reports = _category(session)
    bim = _category(session, "bim")
    pdf = _upload(client, project.id, reports.id, "Vista.pdf", b"%PDF-1.7\npreview").json()
    model = _upload(
        client, project.id, bim.id, "Modelo.rvt", b"revit-binary", "application/octet-stream"
    ).json()

    preview = client.get(
        f"/api/v1/projects/{project.id}/documents/documents/{pdf['document']['id']}/revisions/{pdf['revision']['id']}/preview"
    )
    blocked = client.get(
        f"/api/v1/projects/{project.id}/documents/documents/{model['document']['id']}/revisions/{model['revision']['id']}/preview"
    )

    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("application/pdf")
    assert preview.headers["x-content-type-options"] == "nosniff"
    assert blocked.status_code == 415
    assert blocked.json()["error"]["code"] == "DOCUMENT_PREVIEW_UNAVAILABLE"


def test_preview_uses_server_verified_media_type_not_multipart_header(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "UP-8")
    category = _category(session)
    uploaded = _upload(
        client,
        project.id,
        category.id,
        "Seguro.pdf",
        b"%PDF-1.7\nverified",
        "text/html",
    ).json()

    preview = client.get(
        f"/api/v1/projects/{project.id}/documents/documents/{uploaded['document']['id']}"
        f"/revisions/{uploaded['revision']['id']}/preview"
    )

    assert preview.status_code == 200
    assert preview.headers["content-type"].startswith("application/pdf")


def test_response_build_failure_before_commit_does_not_leave_database_or_object(
    vault_client, session: Session, monkeypatch
):
    from app.documents import service

    client, storage = vault_client
    project = _project(session, "UP-9")
    category = _category(session)
    monkeypatch.setattr(
        service,
        "document_read",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("serialize")),
    )

    with pytest.raises(RuntimeError, match="serialize"):
        _upload(
            client,
            project.id,
            category.id,
            "Fallido.pdf",
            b"%PDF-1.7\nrollback",
        )

    session.expire_all()
    assert session.scalar(select(func.count(ProjectDocument.id))) == 0
    assert [path for path in (storage.root / "objects").rglob("*") if path.is_file()] == []


def test_upload_rejects_blocked_empty_and_cross_project_revision(vault_client, session: Session):
    client, _storage = vault_client
    first_project = _project(session, "UP-5")
    second_project = _project(session, "UP-6")
    category = _category(session)
    blocked = _upload(client, first_project.id, category.id, "virus.pdf.exe", b"MZ", "application/octet-stream")
    empty = _upload(client, first_project.id, category.id, "vacio.pdf", b"")
    created = _upload(client, second_project.id, category.id, "Ajeno.pdf", b"%PDF-1.7\nforeign").json()
    foreign = client.post(
        f"/api/v1/projects/{first_project.id}/documents/documents/{created['document']['id']}/revisions",
        files={"file": ("Ajeno.pdf", b"%PDF-1.7\nnew", "application/pdf")},
    )

    assert blocked.status_code == 415
    assert blocked.json()["error"]["code"] == "DOCUMENT_FILE_TYPE_BLOCKED"
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "DOCUMENT_FILE_EMPTY"
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
