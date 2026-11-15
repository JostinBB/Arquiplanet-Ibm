from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.documents.dependencies import get_document_storage
from app.documents.models import (
    DocumentCategory,
    DocumentTag,
    ProjectDocument,
    ProjectDocumentRevision,
    ProjectDocumentTag,
    ProjectFolder,
)
from app.documents.storage import LocalDocumentStorage, object_storage_key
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


def _project(session: Session, code: str, *, archived: bool = False) -> Project:
    canton_id = session.scalar(select(Canton.id).where(Canton.name == "Cuenca"))
    project = Project(
        code=code,
        display_number=int(code.rsplit("-", 1)[-1]),
        name=f"Obra {code}",
        canton_id=canton_id,
        currency="USD",
        base_date=date(2026, 8, 10),
        archived_at=datetime.now(timezone.utc) if archived else None,
    )
    session.add(project)
    session.commit()
    return project


def _category(session: Session, key: str = "reports") -> DocumentCategory:
    return session.scalar(select(DocumentCategory).where(DocumentCategory.key == key))


def _folder(client, project_id: UUID, category_id: UUID, name: str, parent_id=None) -> dict:
    response = client.post(
        f"/api/v1/projects/{project_id}/documents/folders",
        json={
            "category_id": str(category_id),
            "parent_id": str(parent_id) if parent_id else None,
            "name": name,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def _upload(client, project_id: UUID, category_id: UUID, name: str, content: bytes, folder_id=None) -> dict:
    data = {"category_id": str(category_id)}
    if folder_id is not None:
        data["folder_id"] = str(folder_id)
    response = client.post(
        f"/api/v1/projects/{project_id}/documents/upload",
        data=data,
        files={"file": (name, content, "application/pdf")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def _selection(*, documents: list[dict] | None = None, folders: list[dict] | None = None) -> dict:
    documents = documents or []
    folders = folders or []
    return {
        "document_ids": [item["id"] for item in documents],
        "folder_ids": [item["id"] for item in folders],
        "row_versions": {
            **{item["id"]: item["row_version"] for item in documents},
            **{item["id"]: item["row_version"] for item in folders},
        },
    }


def test_patch_reuses_normalized_tags_and_replaces_associations(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "LIFE-1")
    category = _category(session)
    first = _upload(client, project.id, category.id, "Uno.pdf", b"%PDF-1.7\none")["document"]
    second = _upload(client, project.id, category.id, "Dos.pdf", b"%PDF-1.7\ntwo")["document"]

    updated = client.patch(
        f"/api/v1/projects/{project.id}/documents/documents/{first['id']}",
        json={
            "description": "Documento prioritario",
            "tag_names": ["  Obra   gris ", "OBRA GRIS", "Urgente"],
            "row_version": first["row_version"],
        },
    )
    assert updated.status_code == 200, updated.text
    assert [tag["name"] for tag in updated.json()["tags"]] == ["Obra gris", "Urgente"]

    reused = client.patch(
        f"/api/v1/projects/{project.id}/documents/documents/{second['id']}",
        json={"tag_names": ["obra gris"], "row_version": second["row_version"]},
    )
    assert reused.status_code == 200, reused.text
    assert session.scalar(select(func.count(DocumentTag.id))) == 2

    replaced = client.patch(
        f"/api/v1/projects/{project.id}/documents/documents/{first['id']}",
        json={"tag_names": ["urgente"], "row_version": updated.json()["row_version"]},
    )
    assert replaced.status_code == 200, replaced.text
    assert [tag["name"].casefold() for tag in replaced.json()["tags"]] == ["urgente"]
    assert session.scalar(
        select(func.count(ProjectDocumentTag.tag_id)).where(
            ProjectDocumentTag.document_id == UUID(first["id"])
        )
    ) == 1


def test_bulk_move_is_atomic_when_selected_documents_collide(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "LIFE-2")
    category = _category(session)
    left = _folder(client, project.id, category.id, "Izquierda")
    right = _folder(client, project.id, category.id, "Derecha")
    first = _upload(client, project.id, category.id, "Igual.pdf", b"%PDF-1.7\nleft", left["id"])["document"]
    second = _upload(client, project.id, category.id, "Igual.pdf", b"%PDF-1.7\nright", right["id"])["document"]

    response = client.post(
        f"/api/v1/projects/{project.id}/documents/bulk/move",
        json={
            **_selection(documents=[first, second]),
            "category_id": str(category.id),
            "folder_id": None,
        },
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DOCUMENT_NAME_CONFLICT"
    session.expire_all()
    assert session.get(ProjectDocument, UUID(first["id"])).folder_id == UUID(left["id"])
    assert session.get(ProjectDocument, UUID(second["id"])).folder_id == UUID(right["id"])


def test_bulk_move_changes_category_for_the_whole_folder_tree(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "LIFE-10")
    source = _category(session, "reports")
    target = _category(session, "cad")
    root = _folder(client, project.id, source.id, "Memorias")
    child = _folder(client, project.id, source.id, "Estructura", root["id"])
    document = _upload(
        client,
        project.id,
        source.id,
        "Calculo.pdf",
        b"%PDF-1.7\ncalculation",
        child["id"],
    )["document"]

    response = client.post(
        f"/api/v1/projects/{project.id}/documents/bulk/move",
        json={
            **_selection(folders=[root]),
            "category_id": str(target.id),
            "folder_id": None,
        },
    )

    assert response.status_code == 200, response.text
    session.expire_all()
    root_row = session.get(ProjectFolder, UUID(root["id"]))
    child_row = session.get(ProjectFolder, UUID(child["id"]))
    document_row = session.get(ProjectDocument, UUID(document["id"]))
    assert root_row.category_id == child_row.category_id == document_row.category_id == target.id
    assert child_row.parent_id == root_row.id
    assert document_row.folder_id == child_row.id


def test_trashing_folder_hides_subtree_and_trash_lists_only_group_root(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "LIFE-3")
    category = _category(session)
    root = _folder(client, project.id, category.id, "Planos")
    child = _folder(client, project.id, category.id, "Detalles", root["id"])
    document = _upload(client, project.id, category.id, "Detalle.pdf", b"%PDF-1.7\ndetail", child["id"])["document"]

    trashed = client.post(
        f"/api/v1/projects/{project.id}/documents/trash",
        json=_selection(folders=[root]),
    )
    assert trashed.status_code == 200, trashed.text

    session.expire_all()
    root_row = session.get(ProjectFolder, UUID(root["id"]))
    child_row = session.get(ProjectFolder, UUID(child["id"]))
    document_row = session.get(ProjectDocument, UUID(document["id"]))
    assert root_row.deleted_at is not None
    assert child_row.deleted_at == root_row.deleted_at == document_row.deleted_at
    assert child_row.parent_id == root_row.id
    assert document_row.folder_id == child_row.id

    active = client.get(
        f"/api/v1/projects/{project.id}/documents/items",
        params={"category_id": str(category.id)},
    )
    trash = client.get(f"/api/v1/projects/{project.id}/documents/trash")
    assert active.json()["items"] == []
    assert trash.status_code == 200, trash.text
    assert trash.json()["total"] == 1
    assert trash.json()["items"][0]["kind"] == "folder"
    assert trash.json()["items"][0]["folder"]["id"] == root["id"]


def test_restore_uses_original_parent_or_root_and_rejects_name_conflict(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "LIFE-4")
    category = _category(session)
    parent = _folder(client, project.id, category.id, "Padre")
    child = _folder(client, project.id, category.id, "Hijo", parent["id"])
    document = _upload(client, project.id, category.id, "Memoria.pdf", b"%PDF-1.7\nold")["document"]

    assert client.post(
        f"/api/v1/projects/{project.id}/documents/trash",
        json=_selection(folders=[child], documents=[document]),
    ).status_code == 200
    trashed_child = session.get(ProjectFolder, UUID(child["id"]))
    trashed_document = session.get(ProjectDocument, UUID(document["id"]))
    session.refresh(trashed_child)
    session.refresh(trashed_document)

    restored_child = client.post(
        f"/api/v1/projects/{project.id}/documents/restore",
        json=_selection(folders=[{"id": child["id"], "row_version": trashed_child.row_version}]),
    )
    assert restored_child.status_code == 200, restored_child.text
    assert session.get(ProjectFolder, UUID(child["id"])).parent_id == UUID(parent["id"])

    current_parent = session.get(ProjectFolder, UUID(parent["id"]))
    assert client.post(
        f"/api/v1/projects/{project.id}/documents/trash",
        json=_selection(folders=[{"id": parent["id"], "row_version": current_parent.row_version}]),
    ).status_code == 200
    restored_to_root = client.post(
        f"/api/v1/projects/{project.id}/documents/restore",
        json=_selection(folders=[{"id": child["id"], "row_version": session.get(ProjectFolder, UUID(child["id"])).row_version}]),
    )
    assert restored_to_root.status_code == 200, restored_to_root.text
    assert session.get(ProjectFolder, UUID(child["id"])).parent_id is None

    _upload(client, project.id, category.id, "Memoria.pdf", b"%PDF-1.7\nreplacement")
    conflict = client.post(
        f"/api/v1/projects/{project.id}/documents/restore",
        json=_selection(documents=[{"id": document["id"], "row_version": trashed_document.row_version}]),
    )
    assert conflict.status_code == 409
    assert conflict.json()["error"]["code"] == "DOCUMENT_RESTORE_NAME_CONFLICT"
    assert session.get(ProjectDocument, UUID(document["id"])).deleted_at is not None


def test_purge_waits_30_days_then_deletes_database_and_bytes(vault_client, session: Session):
    client, storage = vault_client
    project = _project(session, "LIFE-5")
    category = _category(session)
    uploaded = _upload(client, project.id, category.id, "Viejo.pdf", b"%PDF-1.7\nold")
    document = uploaded["document"]
    revision = session.get(ProjectDocumentRevision, UUID(uploaded["revision"]["id"]))
    assert client.post(
        f"/api/v1/projects/{project.id}/documents/trash",
        json=_selection(documents=[document]),
    ).status_code == 200

    early = client.delete(
        f"/api/v1/projects/{project.id}/documents/trash/document/{document['id']}"
    )
    assert early.status_code == 409
    assert early.json()["error"]["code"] == "DOCUMENT_PURGE_NOT_READY"

    row = session.get(ProjectDocument, UUID(document["id"]))
    row.purge_after = datetime.now(timezone.utc) - timedelta(seconds=1)
    session.commit()
    purged = client.delete(
        f"/api/v1/projects/{project.id}/documents/trash/document/{document['id']}"
    )
    assert purged.status_code == 204, purged.text
    assert session.get(ProjectDocument, UUID(document["id"])) is None
    assert not storage.exists(revision.storage_key)


def test_purge_restores_quarantine_when_database_commit_fails(vault_client, session: Session, monkeypatch):
    client, storage = vault_client
    project = _project(session, "LIFE-6")
    category = _category(session)
    uploaded = _upload(client, project.id, category.id, "Rollback.pdf", b"%PDF-1.7\nkeep")
    document_id = UUID(uploaded["document"]["id"])
    revision = session.get(ProjectDocumentRevision, UUID(uploaded["revision"]["id"]))
    assert client.post(
        f"/api/v1/projects/{project.id}/documents/trash",
        json=_selection(documents=[uploaded["document"]]),
    ).status_code == 200
    row = session.get(ProjectDocument, document_id)
    row.purge_after = datetime.now(timezone.utc) - timedelta(seconds=1)
    session.commit()

    real_commit = session.commit
    monkeypatch.setattr(session, "commit", lambda: (_ for _ in ()).throw(RuntimeError("db down")))
    with pytest.raises(RuntimeError, match="db down"):
        client.delete(
            f"/api/v1/projects/{project.id}/documents/trash/document/{document_id}"
        )
    monkeypatch.setattr(session, "commit", real_commit)

    session.expire_all()
    assert session.get(ProjectDocument, document_id) is not None
    assert storage.exists(revision.storage_key)


def test_purge_failure_after_commit_is_reconciled_later(
    vault_client, session: Session, monkeypatch
):
    from app.documents import lifecycle

    client, storage = vault_client
    project = _project(session, "LIFE-11")
    category = _category(session)
    uploaded = _upload(client, project.id, category.id, "Pendiente.pdf", b"%PDF-1.7\npending")
    document_id = UUID(uploaded["document"]["id"])
    revision = session.get(ProjectDocumentRevision, UUID(uploaded["revision"]["id"]))
    assert client.post(
        f"/api/v1/projects/{project.id}/documents/trash",
        json=_selection(documents=[uploaded["document"]]),
    ).status_code == 200
    row = session.get(ProjectDocument, document_id)
    row.purge_after = datetime.now(timezone.utc) - timedelta(seconds=1)
    session.commit()
    real_purge = storage.purge
    monkeypatch.setattr(
        storage,
        "purge",
        lambda _batch: (_ for _ in ()).throw(OSError("disk busy")),
    )

    response = client.delete(
        f"/api/v1/projects/{project.id}/documents/trash/document/{document_id}"
    )

    assert response.status_code == 204
    assert session.get(ProjectDocument, document_id) is None
    assert not storage.exists(revision.storage_key)
    assert storage.list_quarantine_batches()

    monkeypatch.setattr(storage, "purge", real_purge)
    result = lifecycle.reconcile_document_storage(session, storage)

    assert result.purged_objects == 1
    assert result.restored_objects == 0
    assert storage.list_quarantine_batches() == []


def test_reconciliation_restores_quarantined_bytes_still_referenced_by_database(
    vault_client, session: Session
):
    from app.documents import lifecycle

    client, storage = vault_client
    project = _project(session, "LIFE-12")
    category = _category(session)
    uploaded = _upload(client, project.id, category.id, "Vigente.pdf", b"%PDF-1.7\nkeep")
    revision = session.get(ProjectDocumentRevision, UUID(uploaded["revision"]["id"]))
    storage.quarantine([revision.storage_key], UUID(int=12))

    result = lifecycle.reconcile_document_storage(session, storage)

    assert result.restored_objects == 1
    assert result.purged_objects == 0
    assert storage.exists(revision.storage_key)
    assert storage.list_quarantine_batches() == []


def test_reconciliation_continues_after_one_isolated_storage_error(
    vault_client, session: Session, monkeypatch
):
    from app.documents import lifecycle

    _client, storage = vault_client
    keys = [
        object_storage_key(UUID(int=21), UUID(int=22), UUID(int=23)),
        object_storage_key(UUID(int=31), UUID(int=32), UUID(int=33)),
    ]
    for key in keys:
        storage.commit(storage.stage(BytesIO(b"orphan"), max_bytes=10), key)
    storage.quarantine([keys[0]], UUID(int=21))
    storage.quarantine([keys[1]], UUID(int=31))
    real_purge = storage.purge

    def purge_with_one_failure(batch):
        if batch.entries[0].original_key == keys[0]:
            raise OSError("locked")
        real_purge(batch)

    monkeypatch.setattr(storage, "purge", purge_with_one_failure)

    result = lifecycle.reconcile_document_storage(session, storage)

    assert result.purged_objects == 1
    assert result.restored_objects == 0
    assert result.failed_objects == 1
    remaining = {
        entry.original_key
        for batch in storage.list_quarantine_batches()
        for entry in batch.entries
    }
    assert remaining == {keys[0]}


def test_archived_project_blocks_mutations_but_keeps_download(vault_client, session: Session):
    client, _storage = vault_client
    project = _project(session, "LIFE-7")
    category = _category(session)
    uploaded = _upload(client, project.id, category.id, "Conservado.pdf", b"%PDF-1.7\nkeep")
    project.archived_at = datetime.now(timezone.utc)
    session.commit()

    patch = client.patch(
        f"/api/v1/projects/{project.id}/documents/documents/{uploaded['document']['id']}",
        json={"description": "No", "row_version": uploaded["document"]["row_version"]},
    )
    trash = client.post(
        f"/api/v1/projects/{project.id}/documents/trash",
        json=_selection(documents=[uploaded["document"]]),
    )
    download = client.get(
        f"/api/v1/projects/{project.id}/documents/documents/{uploaded['document']['id']}/download"
    )

    assert patch.status_code == trash.status_code == 409
    assert patch.json()["error"]["code"] == "PROJECT_ARCHIVED_READ_ONLY"
    assert download.status_code == 200
    assert download.content == b"%PDF-1.7\nkeep"


def test_project_delete_removes_nested_catalog_root_documents_and_all_bytes(vault_client, session: Session):
    client, storage = vault_client
    project = _project(session, "LIFE-8")
    category = _category(session)
    root = _folder(client, project.id, category.id, "Planos")
    child = _folder(client, project.id, category.id, "Detalles", root["id"])
    nested = _upload(client, project.id, category.id, "Detalle.pdf", b"%PDF-1.7\nnested", child["id"])
    root_document = _upload(client, project.id, category.id, "Raiz.pdf", b"%PDF-1.7\nroot")
    keys = [
        session.get(ProjectDocumentRevision, UUID(item["revision"]["id"])).storage_key
        for item in (nested, root_document)
    ]

    response = client.delete(f"/api/v1/projects/{project.id}")

    assert response.status_code == 204, response.text
    assert session.get(Project, project.id) is None
    assert session.scalar(select(func.count(ProjectFolder.id)).where(ProjectFolder.project_id == project.id)) == 0
    assert session.scalar(select(func.count(ProjectDocument.id)).where(ProjectDocument.project_id == project.id)) == 0
    assert all(not storage.exists(key) for key in keys)


def test_storage_prepare_failure_prevents_project_delete(vault_client, session: Session, monkeypatch):
    client, storage = vault_client
    project = _project(session, "LIFE-9")
    category = _category(session)
    uploaded = _upload(client, project.id, category.id, "Protegido.pdf", b"%PDF-1.7\nkeep")
    revision = session.get(ProjectDocumentRevision, UUID(uploaded["revision"]["id"]))
    monkeypatch.setattr(storage, "quarantine", lambda *_args, **_kwargs: (_ for _ in ()).throw(OSError("disk")))

    with pytest.raises(OSError, match="disk"):
        client.delete(f"/api/v1/projects/{project.id}")

    session.expire_all()
    assert session.get(Project, project.id) is not None
    assert storage.exists(revision.storage_key)
