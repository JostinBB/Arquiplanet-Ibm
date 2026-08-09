from functools import lru_cache
from pathlib import Path

from app.core.config import get_settings
from app.documents.storage import DocumentStorage, LocalDocumentStorage


@lru_cache
def get_document_storage() -> DocumentStorage:
    return LocalDocumentStorage(Path(get_settings().document_storage_root))
