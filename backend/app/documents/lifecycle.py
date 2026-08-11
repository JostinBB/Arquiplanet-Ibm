from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence
from uuid import UUID, uuid4

from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.documents import repository
from app.documents.models import ProjectDocument, ProjectFolder
from app.documents.storage import (
    DocumentStorage,
    QuarantineBatch,
    QuarantinedObject,
)


@dataclass(frozen=True)
class ProjectDocumentDeletion:
    project_id: UUID
    quarantined: Sequence[QuarantinedObject]


def _batch(entries: Sequence[QuarantinedObject]) -> QuarantineBatch | None:
    if not entries:
        return None
    parts = entries[0].quarantine_key.split("/", 2)
    if len(parts) < 3 or parts[0] != "quarantine":
        raise ValueError("Invalid quarantine key")
    return QuarantineBatch(token=UUID(parts[1]), entries=tuple(entries))


def prepare_project_deletion(
    session: Session,
    storage: DocumentStorage,
    project_id: UUID,
) -> ProjectDocumentDeletion:
    folders = repository.list_project_folders(session, project_id, include_deleted=True)
    repository.lock_folders(
        session,
        project_id,
        {folder.id for folder in folders},
        include_deleted=True,
    )
    documents = repository.list_project_documents(session, project_id, include_deleted=True)
    repository.lock_documents(
        session,
        project_id,
        {document.id for document in documents},
        include_deleted=True,
    )
    revisions = repository.list_project_revisions(session, project_id)
    batch = storage.quarantine(
        [revision.storage_key for revision in revisions],
        uuid4(),
    )
    return ProjectDocumentDeletion(project_id=project_id, quarantined=batch.entries)


def delete_project_document_catalog(session: Session, project_id: UUID) -> None:
    folders = repository.list_project_folders(session, project_id, include_deleted=True)
    session.execute(
        delete(ProjectDocument).where(ProjectDocument.project_id == project_id)
    )
    session.flush()

    folder_by_id = {folder.id: folder for folder in folders}

    def depth(folder: ProjectFolder) -> int:
        result = 0
        current = folder
        visited: set[UUID] = set()
        while current.parent_id is not None and current.parent_id in folder_by_id:
            if current.id in visited:
                raise ValueError("Document folder cycle")
            visited.add(current.id)
            result += 1
            current = folder_by_id[current.parent_id]
        return result

    for folder in sorted(folders, key=lambda item: (depth(item), str(item.id)), reverse=True):
        session.execute(delete(ProjectFolder).where(ProjectFolder.id == folder.id))
        session.flush()


def restore_project_deletion(
    storage: DocumentStorage,
    prepared: ProjectDocumentDeletion,
) -> None:
    batch = _batch(prepared.quarantined)
    if batch is not None:
        storage.restore(batch)


def finalize_project_deletion(
    storage: DocumentStorage,
    prepared: ProjectDocumentDeletion,
) -> None:
    batch = _batch(prepared.quarantined)
    if batch is not None:
        storage.purge(batch)
