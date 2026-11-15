from __future__ import annotations

import json
import os
import re
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Sequence
from uuid import UUID
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

from app.documents.storage import DocumentStorage


_INVALID_COMPONENT = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_ALREADY_COMPRESSED = {
    ".7z", ".avi", ".dwg", ".dxf", ".gif", ".ifc", ".jpeg", ".jpg",
    ".mp4", ".png", ".rar", ".rvt", ".webp", ".zip",
}


@dataclass(frozen=True)
class ArchiveEntry:
    revision_id: UUID
    storage_key: str
    archive_path: str
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class PreparedArchive:
    path: Path
    download_name: str
    size_bytes: int


def _safe_component(value: str) -> str:
    value = unicodedata.normalize("NFKC", value)
    value = _INVALID_COMPONENT.sub("_", value).strip().rstrip(". ")
    return value or "archivo"


def _safe_path(value: str) -> str:
    parts = [_safe_component(part) for part in PurePosixPath(value).parts if part not in {"", ".", ".."}]
    return "/".join(parts) or "archivo"


def _with_suffix(path: str, number: int) -> str:
    pure = PurePosixPath(path)
    suffix = pure.suffix
    stem = pure.name[: -len(suffix)] if suffix else pure.name
    name = f"{stem} ({number}){suffix}"
    return str(pure.with_name(name))


def _compression(path: str, size_bytes: int) -> int:
    if size_bytes > 100 * 1024 * 1024 or PurePosixPath(path).suffix.casefold() in _ALREADY_COMPRESSED:
        return ZIP_STORED
    return ZIP_DEFLATED


def build_archive(
    storage: DocumentStorage,
    entries: Sequence[ArchiveEntry],
    manifest: dict[str, object],
    temp_root: Path,
    *,
    download_name: str,
) -> PreparedArchive:
    temp_root.mkdir(parents=True, exist_ok=True)
    handle, raw_path = tempfile.mkstemp(prefix="arquiplanet-", suffix=".zip", dir=temp_root)
    os.close(handle)
    path = Path(raw_path)
    assigned: dict[UUID, str] = {}
    used: set[str] = set()
    ordered = sorted(entries, key=lambda item: (_safe_path(item.archive_path).casefold(), str(item.revision_id)))
    try:
        with ZipFile(path, mode="w", allowZip64=True) as target:
            for entry in ordered:
                candidate = _safe_path(entry.archive_path)
                archive_path = candidate
                counter = 2
                while archive_path.casefold() in used:
                    archive_path = _with_suffix(candidate, counter)
                    counter += 1
                used.add(archive_path.casefold())
                assigned[entry.revision_id] = archive_path
                info = ZipInfo(archive_path, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = _compression(archive_path, entry.size_bytes)
                with storage.open(entry.storage_key) as source, target.open(info, mode="w", force_zip64=True) as destination:
                    shutil.copyfileobj(source, destination, length=1024 * 1024)

            files = manifest.get("files")
            if isinstance(files, list):
                for item in files:
                    if isinstance(item, dict):
                        try:
                            revision_id = UUID(str(item["revision_id"]))
                        except (KeyError, TypeError, ValueError):
                            continue
                        if revision_id in assigned:
                            item["archive_path"] = assigned[revision_id]
                files.sort(key=lambda item: str(item.get("archive_path", "")).casefold() if isinstance(item, dict) else "")
            manifest_bytes = json.dumps(
                manifest, ensure_ascii=False, indent=2, sort_keys=True
            ).encode("utf-8")
            manifest_info = ZipInfo("manifesto-arquiplanet.json", date_time=(1980, 1, 1, 0, 0, 0))
            manifest_info.compress_type = ZIP_DEFLATED
            target.writestr(manifest_info, manifest_bytes)
        return PreparedArchive(path, download_name, path.stat().st_size)
    except Exception:
        path.unlink(missing_ok=True)
        raise
