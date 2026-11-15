from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Protocol, Sequence
from uuid import UUID, uuid4


_OBJECT_KEY = re.compile(
    r"^objects/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)
_STAGING_KEY = re.compile(
    r"^staging/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.part$"
)
_QUARANTINE_KEY = re.compile(
    r"^quarantine/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})/"
    r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$"
)


class StorageLimitExceeded(ValueError):
    def __init__(self, max_bytes: int) -> None:
        super().__init__(f"File exceeds {max_bytes} bytes")
        self.max_bytes = max_bytes


class InvalidStorageKey(ValueError):
    pass


@dataclass(frozen=True)
class StagedObject:
    staging_key: str
    size_bytes: int
    sha256: str


@dataclass(frozen=True)
class QuarantinedObject:
    original_key: str
    quarantine_key: str


@dataclass(frozen=True)
class QuarantineBatch:
    token: UUID
    entries: tuple[QuarantinedObject, ...]


class DocumentStorage(Protocol):
    def stage(self, stream: BinaryIO, *, max_bytes: int) -> StagedObject:
        raise NotImplementedError

    def commit(self, staged: StagedObject, storage_key: str) -> None:
        raise NotImplementedError

    def open(self, storage_key: str) -> BinaryIO:
        raise NotImplementedError

    def exists(self, storage_key: str) -> bool:
        raise NotImplementedError

    def discard_staged(self, staging_key: str) -> None:
        raise NotImplementedError

    def quarantine(self, storage_keys: Sequence[str], token: UUID) -> QuarantineBatch:
        raise NotImplementedError

    def restore(self, batch: QuarantineBatch) -> None:
        raise NotImplementedError

    def purge(self, batch: QuarantineBatch) -> None:
        raise NotImplementedError

    def list_quarantine_batches(self) -> list[QuarantineBatch]:
        raise NotImplementedError


def object_storage_key(project_id: UUID, document_id: UUID, revision_id: UUID) -> str:
    return f"objects/{project_id}/{document_id}/{revision_id}"


class LocalDocumentStorage:
    def __init__(self, root: Path, *, chunk_size: int = 1024 * 1024) -> None:
        if chunk_size <= 0:
            raise ValueError("chunk_size must be positive")
        self.root = root.resolve()
        self.chunk_size = chunk_size
        for name in ("objects", "staging", "quarantine"):
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def _path(self, key: str, pattern: re.Pattern[str]) -> Path:
        if not pattern.fullmatch(key):
            raise InvalidStorageKey(key)
        pure = PurePosixPath(key)
        if pure.is_absolute() or ".." in pure.parts or "\\" in key:
            raise InvalidStorageKey(key)
        candidate = self.root.joinpath(*pure.parts)
        current = self.root
        for part in pure.parts:
            current = current / part
            if current.exists() and current.is_symlink():
                raise InvalidStorageKey(key)
        resolved = candidate.resolve(strict=False)
        if not resolved.is_relative_to(self.root):
            raise InvalidStorageKey(key)
        return candidate

    def _object_path(self, storage_key: str) -> Path:
        return self._path(storage_key, _OBJECT_KEY)

    def _staging_path(self, staging_key: str) -> Path:
        return self._path(staging_key, _STAGING_KEY)

    def stage(self, stream: BinaryIO, *, max_bytes: int) -> StagedObject:
        if max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        key = f"staging/{uuid4()}.part"
        path = self._staging_path(key)
        digest = hashlib.sha256()
        size = 0
        try:
            with path.open("xb") as target:
                while chunk := stream.read(self.chunk_size):
                    size += len(chunk)
                    if size > max_bytes:
                        raise StorageLimitExceeded(max_bytes)
                    digest.update(chunk)
                    target.write(chunk)
                target.flush()
                os.fsync(target.fileno())
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return StagedObject(staging_key=key, size_bytes=size, sha256=digest.hexdigest())

    def commit(self, staged: StagedObject, storage_key: str) -> None:
        source = self._staging_path(staged.staging_key)
        destination = self._object_path(storage_key)
        if not source.is_file():
            raise FileNotFoundError(staged.staging_key)
        if destination.exists():
            raise FileExistsError(storage_key)
        destination.parent.mkdir(parents=True, exist_ok=True)
        os.replace(source, destination)

    def open(self, storage_key: str) -> BinaryIO:
        return self._object_path(storage_key).open("rb")

    def exists(self, storage_key: str) -> bool:
        return self._object_path(storage_key).is_file()

    def discard_staged(self, staging_key: str) -> None:
        self._staging_path(staging_key).unlink(missing_ok=True)

    def _quarantine_path(self, token: UUID, storage_key: str) -> tuple[str, Path]:
        object_match = _OBJECT_KEY.fullmatch(storage_key)
        if object_match is None:
            raise InvalidStorageKey(storage_key)
        suffix = "/".join(object_match.groups())
        key = f"quarantine/{token}/{suffix}"
        candidate = self.root.joinpath(*PurePosixPath(key).parts)
        resolved = candidate.resolve(strict=False)
        if not resolved.is_relative_to(self.root / "quarantine"):
            raise InvalidStorageKey(storage_key)
        return key, candidate

    def quarantine(self, storage_keys: Sequence[str], token: UUID) -> QuarantineBatch:
        unique_keys = tuple(dict.fromkeys(storage_keys))
        sources = [(key, self._object_path(key)) for key in unique_keys]
        missing = [key for key, path in sources if not path.is_file()]
        if missing:
            raise FileNotFoundError(missing[0])
        moved: list[QuarantinedObject] = []
        try:
            for key, source in sources:
                quarantine_key, destination = self._quarantine_path(token, key)
                destination.parent.mkdir(parents=True, exist_ok=True)
                if destination.exists():
                    raise FileExistsError(quarantine_key)
                os.replace(source, destination)
                moved.append(QuarantinedObject(key, quarantine_key))
        except Exception:
            self.restore(QuarantineBatch(token=token, entries=tuple(moved)))
            raise
        return QuarantineBatch(token=token, entries=tuple(moved))

    def restore(self, batch: QuarantineBatch) -> None:
        planned: list[tuple[Path, Path]] = []
        for entry in batch.entries:
            expected_key, source = self._quarantine_path(batch.token, entry.original_key)
            if entry.quarantine_key != expected_key:
                raise InvalidStorageKey(entry.quarantine_key)
            destination = self._object_path(entry.original_key)
            if not source.is_file():
                raise FileNotFoundError(entry.quarantine_key)
            if destination.exists():
                raise FileExistsError(entry.original_key)
            planned.append((source, destination))
        for source, destination in reversed(planned):
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, destination)
        self._remove_empty_quarantine(batch.token)

    def purge(self, batch: QuarantineBatch) -> None:
        paths: list[Path] = []
        for entry in batch.entries:
            expected_key, path = self._quarantine_path(batch.token, entry.original_key)
            if entry.quarantine_key != expected_key:
                raise InvalidStorageKey(entry.quarantine_key)
            paths.append(path)
        for path in paths:
            path.unlink(missing_ok=True)
        self._remove_empty_quarantine(batch.token)

    def list_quarantine_batches(self) -> list[QuarantineBatch]:
        grouped: dict[UUID, list[QuarantinedObject]] = {}
        quarantine_root = self.root / "quarantine"
        for path in quarantine_root.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            quarantine_key = path.relative_to(self.root).as_posix()
            match = _QUARANTINE_KEY.fullmatch(quarantine_key)
            if match is None:
                continue
            token_value, project_id, document_id, revision_id = match.groups()
            token = UUID(token_value)
            grouped.setdefault(token, []).append(
                QuarantinedObject(
                    original_key=f"objects/{project_id}/{document_id}/{revision_id}",
                    quarantine_key=quarantine_key,
                )
            )
        return [
            QuarantineBatch(
                token=token,
                entries=tuple(
                    sorted(grouped[token], key=lambda entry: entry.original_key)
                ),
            )
            for token in sorted(grouped, key=str)
        ]

    def _remove_empty_quarantine(self, token: UUID) -> None:
        token_root = self.root / "quarantine" / str(token)
        if not token_root.exists():
            return
        directories = sorted(
            (path for path in token_root.rglob("*") if path.is_dir()),
            key=lambda path: len(path.parts),
            reverse=True,
        )
        for directory in directories:
            try:
                directory.rmdir()
            except OSError:
                continue
        try:
            token_root.rmdir()
        except OSError:
            pass
