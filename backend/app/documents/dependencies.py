from functools import lru_cache
import os
from pathlib import Path

from app.core.config import get_settings
from app.documents.storage import DocumentStorage, LocalDocumentStorage


@lru_cache
def get_document_storage() -> DocumentStorage:
    configured = get_settings().document_storage_root
    root = Path(configured)
    if os.name == "nt" and configured.startswith("/"):
        root = Path.cwd() / "tmp" / "project-files"
    return LocalDocumentStorage(root)
