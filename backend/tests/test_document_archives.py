from __future__ import annotations

import json
from datetime import date
from io import BytesIO
from pathlib import Path
from pathlib import PurePosixPath
from types import SimpleNamespace
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.documents.archive import ArchiveEntry, build_archive
from app.documents.dependencies import get_document_storage
from app.documents.models import DocumentCategory, ProjectDocumentRevision
from app.documents.storage import LocalDocumentStorage
from app.locations.models import Canton
from app.projects.models import Project


@pytest.fixture
def vault_client(client: TestClient, tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path / "vault")
    client.app.dependency_overrides[get_document_storage] = lambda: storage
    yield client, storage
    client.app.dependency_overrides.pop(get_document_storage, None)


def _project(session: Session, code: str) -> Project:
    canton_id = session.scalar(select(Canton.id).where(Canton.name == "Cuenca"))
    project = Project(
        code=code,
        display_number=int(code.rsplit("-", 1)[-1]),
        name=f"Obra {code}",
        canton_id=canton_id,
        currency="USD",
        base_date=date(2026, 8, 10),
    )
    session.add(project)
    session.commit()
    return project


def _category(session: Session, key: str = "reports") -> DocumentCategory:
    return session.scalar(select(DocumentCategory).where(DocumentCategory.key == key))


def _folder(client, project_id, category_id, name, parent_id=None):
    response = client.post(
        f"/api/v1/projects/{project_id}/documents/folders",
        json={"category_id": str(category_id), "parent_id": parent_id, "name": name},
    )
    assert response.status_code == 201
    return response.json()


def _upload(client, project_id, category_id, name, content, folder_id=None):
    data = {"category_id": str(category_id)}
    if folder_id:
        data["folder_id"] = folder_id
    response = client.post(
        f"/api/v1/projects/{project_id}/documents/upload",
        data=data,
        files={"file": (name, content, "application/pdf")},
    )
    assert response.status_code == 201
    return response.json()


def _zip(response) -> ZipFile:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/zip"
    assert "attachment" in response.headers["content-disposition"]
    return ZipFile(BytesIO(response.content))


def test_selected_zip_expands_descendants_deduplicates_and_writes_manifest(
    vault_client, session: Session
):
    client, _storage = vault_client
    project = _project(session, "ZIP-1")
    category = _category(session)
    root = _folder(client, project.id, category.id, "Memorias")
    child = _folder(client, project.id, category.id, "Estructura", root["id"])
    root_doc = _upload(
        client, project.id, category.id, "General.pdf", b"%PDF-1.7\ngeneral", root["id"]
    )
    child_doc = _upload(
        client, project.id, category.id, "Calculo.pdf", b"%PDF-1.7\ncalculo", child["id"]
    )

    response = client.post(
        f"/api/v1/projects/{project.id}/documents/download.zip",
        json={
            "document_ids": [child_doc["document"]["id"]],
            "folder_ids": [root["id"]],
            "include_history": False,
        },
    )

    with _zip(response) as archive:
        names = archive.namelist()
        assert names.count("Memorias e informes/Memorias/Estructura/Calculo.pdf") == 1
        assert "Memorias e informes/Memorias/General.pdf" in names
        assert "manifesto-arquiplanet.json" in names
        assert all("objects/" not in name and str(project.id) not in name for name in names)
        manifest = json.loads(archive.read("manifesto-arquiplanet.json"))
        assert manifest["project"]["id"] == str(project.id)
        assert manifest["project"]["name"] == project.name
        assert len(manifest["files"]) == 2
        assert {item["archive_path"] for item in manifest["files"]} == {
            "Memorias e informes/Memorias/Estructura/Calculo.pdf",
            "Memorias e informes/Memorias/General.pdf",
        }
        assert all(len(item["sha256"]) == 64 and item["size_bytes"] > 0 for item in manifest["files"])


def test_history_zip_keeps_current_in_place_and_previous_revisions_separate(
    vault_client, session: Session
):
    client, _storage = vault_client
    project = _project(session, "ZIP-2")
    category = _category(session)
    first = _upload(client, project.id, category.id, "Informe.pdf", b"%PDF-1.7\nfirst")
    second = _upload(client, project.id, category.id, "Informe.pdf", b"%PDF-1.7\nsecond")

    response = client.post(
        f"/api/v1/projects/{project.id}/documents/download.zip",
        json={
            "document_ids": [first["document"]["id"]],
            "folder_ids": [],
            "include_history": True,
        },
    )

    with _zip(response) as archive:
        assert archive.read("Memorias e informes/Informe.pdf") == b"%PDF-1.7\nsecond"
        old_name = "Memorias e informes/_historial/Informe.pdf/revision-0001/Informe.pdf"
        assert archive.read(old_name) == b"%PDF-1.7\nfirst"
        assert second["revision"]["sha256"] in archive.read("manifesto-arquiplanet.json").decode()


def test_download_all_and_selection_validation_are_project_scoped(vault_client, session: Session):
    client, _storage = vault_client
    first = _project(session, "ZIP-3")
    second = _project(session, "ZIP-4")
    category = _category(session)
    own = _upload(client, first.id, category.id, "Propio.pdf", b"%PDF-1.7\nown")
    foreign = _upload(client, second.id, category.id, "Privado.pdf", b"%PDF-1.7\nprivate")

    all_response = client.get(
        f"/api/v1/projects/{first.id}/documents/download-all.zip",
        params={"include_history": "false"},
    )
    with _zip(all_response) as archive:
        assert "Memorias e informes/Propio.pdf" in archive.namelist()
        assert all("Privado" not in name for name in archive.namelist())

    foreign_response = client.post(
        f"/api/v1/projects/{first.id}/documents/download.zip",
        json={"document_ids": [foreign["document"]["id"]], "folder_ids": []},
    )
    empty = client.post(
        f"/api/v1/projects/{first.id}/documents/download.zip",
        json={"document_ids": [], "folder_ids": []},
    )
    assert own["document"]["id"]
    assert foreign_response.status_code == 404
    assert foreign_response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"
    assert empty.status_code == 422
    assert empty.json()["error"]["code"] == "DOCUMENT_ARCHIVE_EMPTY"


def test_missing_object_aborts_archive_without_partial_response(vault_client, session: Session):
    client, storage = vault_client
    project = _project(session, "ZIP-5")
    category = _category(session)
    uploaded = _upload(client, project.id, category.id, "Faltante.pdf", b"%PDF-1.7\nmissing")
    revision = session.get(ProjectDocumentRevision, UUID(uploaded["revision"]["id"]))
    storage.root.joinpath(*PurePosixPath(revision.storage_key).parts).unlink()

    response = client.post(
        f"/api/v1/projects/{project.id}/documents/download.zip",
        json={"document_ids": [uploaded["document"]["id"]], "folder_ids": []},
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DOCUMENT_OBJECT_MISSING"


def test_archive_rejects_total_uncompressed_bytes_before_building_zip(
    vault_client, session: Session, monkeypatch
):
    from app.documents import service

    client, _storage = vault_client
    project = _project(session, "ZIP-6")
    category = _category(session)
    uploaded = _upload(
        client,
        project.id,
        category.id,
        "Pesado.pdf",
        b"%PDF-1.7\nmore-than-limit",
    )
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            document_zip_max_selection=2_000,
            document_zip_max_revisions=5_000,
            document_zip_max_bytes=8,
        ),
    )

    response = client.post(
        f"/api/v1/projects/{project.id}/documents/download.zip",
        json={"document_ids": [uploaded["document"]["id"]], "folder_ids": []},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "DOCUMENT_ARCHIVE_TOO_LARGE"


def test_archive_rejects_unbounded_revision_history(
    vault_client, session: Session, monkeypatch
):
    from app.documents import service

    client, _storage = vault_client
    project = _project(session, "ZIP-7")
    category = _category(session)
    first = _upload(client, project.id, category.id, "Historia.pdf", b"%PDF-1.7\none")
    _upload(client, project.id, category.id, "Historia.pdf", b"%PDF-1.7\ntwo")
    monkeypatch.setattr(
        service,
        "get_settings",
        lambda: SimpleNamespace(
            document_zip_max_selection=2_000,
            document_zip_max_revisions=1,
            document_zip_max_bytes=8 * 1024 * 1024 * 1024,
        ),
    )

    response = client.post(
        f"/api/v1/projects/{project.id}/documents/download.zip",
        json={
            "document_ids": [first["document"]["id"]],
            "folder_ids": [],
            "include_history": True,
        },
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "DOCUMENT_ARCHIVE_TOO_LARGE"


def test_archive_builder_resolves_sanitized_collisions_deterministically(tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path / "vault")
    first = storage.stage(BytesIO(b"one"), max_bytes=10)
    second = storage.stage(BytesIO(b"two"), max_bytes=10)
    first_key = "objects/00000000-0000-0000-0000-000000000001/00000000-0000-0000-0000-000000000002/00000000-0000-0000-0000-000000000003"
    second_key = "objects/00000000-0000-0000-0000-000000000001/00000000-0000-0000-0000-000000000002/00000000-0000-0000-0000-000000000004"
    storage.commit(first, first_key)
    storage.commit(second, second_key)
    entries = [
        ArchiveEntry(UUID(int=3), first_key, "Planos/Detalle?.pdf", 3, first.sha256),
        ArchiveEntry(UUID(int=4), second_key, "Planos/Detalle*.pdf", 3, second.sha256),
    ]

    prepared = build_archive(
        storage,
        entries,
        {"project": {"name": "Prueba"}, "files": []},
        tmp_path / "exports",
        download_name="obra.zip",
    )

    with ZipFile(prepared.path) as archive:
        assert archive.namelist() == [
            "Planos/Detalle_.pdf",
            "Planos/Detalle_ (2).pdf",
            "manifesto-arquiplanet.json",
        ]
        assert archive.getinfo("manifesto-arquiplanet.json").compress_type == ZIP_DEFLATED
    prepared.path.unlink()
