from __future__ import annotations

from dataclasses import dataclass
import logging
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


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ProjectDocumentDeletion:
    project_id: UUID
    quarantined: Sequence[QuarantinedObject]


@dataclass(frozen=True)
class DocumentStorageReconciliation:
    restored_objects: int
    purged_objects: int
    failed_objects: int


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
        finalize_quarantine(storage, batch)


def finalize_quarantine(
    storage: DocumentStorage,
    batch: QuarantineBatch,
) -> bool:
    try:
        storage.purge(batch)
    except OSError:
        logger.exception(
            "Document bytes remain in durable quarantine for later reconciliation",
            extra={"quarantine_token": str(batch.token)},
        )
        return False
    return True


def reconcile_document_storage(
    session: Session,
    storage: DocumentStorage,
) -> DocumentStorageReconciliation:
    batches = storage.list_quarantine_batches()
    storage_keys = {
        entry.original_key for batch in batches for entry in batch.entries
    }
    referenced = repository.existing_revision_storage_keys(session, storage_keys)
    restored_objects = 0
    purged_objects = 0
    failed_objects = 0
    for batch in batches:
        for entry in batch.entries:
            single = QuarantineBatch(batch.token, (entry,))
            try:
                if entry.original_key in referenced:
                    storage.restore(single)
                    restored_objects += 1
                else:
                    storage.purge(single)
                    purged_objects += 1
            except OSError:
                failed_objects += 1
                logger.exception(
                    "Isolated document quarantine object could not be reconciled",
                    extra={
                        "quarantine_token": str(batch.token),
                        "storage_key": entry.original_key,
                    },
                )
    return DocumentStorageReconciliation(
        restored_objects=restored_objects,
        purged_objects=purged_objects,
        failed_objects=failed_objects,
    )
