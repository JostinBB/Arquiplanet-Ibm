from __future__ import annotations

from hashlib import sha256
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import pytest

from app.core.config import Settings
from app.documents.security import (
    DocumentNameError,
    detected_preview_kind,
    normalized_name_key,
    validate_document_name,
)
from app.documents.storage import (
    InvalidStorageKey,
    LocalDocumentStorage,
    QuarantineBatch,
    QuarantinedObject,
    StorageLimitExceeded,
    object_storage_key,
)


def test_local_storage_stages_hashes_and_commits_without_visible_name(tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path)
    payload = b"arquiplanet-plan-pdf"

    staged = storage.stage(BytesIO(payload), max_bytes=1024)
    key = object_storage_key(uuid4(), uuid4(), uuid4())
    storage.commit(staged, key)

    assert staged.size_bytes == len(payload)
    assert staged.sha256 == sha256(payload).hexdigest()
    assert "plano" not in key
    assert storage.exists(key)
    with storage.open(key) as stored:
        assert stored.read() == payload
    assert not (tmp_path / staged.staging_key).exists()


def test_local_storage_rejects_stream_larger_than_configured_limit(tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path, chunk_size=4)

    with pytest.raises(StorageLimitExceeded) as error:
        storage.stage(BytesIO(b"123456789"), max_bytes=8)

    assert error.value.max_bytes == 8
    assert list((tmp_path / "staging").iterdir()) == []


@pytest.mark.parametrize(
    "key",
    [
        "../outside",
        "objects/../../outside",
        "/absolute/path",
        r"C:\absolute\path",
        r"objects\project\document",
        "objects//missing-segment",
    ],
)
def test_local_storage_never_accepts_client_paths(tmp_path: Path, key: str):
    storage = LocalDocumentStorage(tmp_path)

    with pytest.raises(InvalidStorageKey):
        storage.open(key)


def test_local_storage_quarantine_can_restore_or_purge(tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path)
    keys = [object_storage_key(uuid4(), uuid4(), uuid4()) for _ in range(2)]
    for key, payload in zip(keys, (b"one", b"two"), strict=True):
        storage.commit(storage.stage(BytesIO(payload), max_bytes=10), key)

    restored_batch = storage.quarantine(keys, uuid4())
    assert all(not storage.exists(key) for key in keys)
    storage.restore(restored_batch)
    assert all(storage.exists(key) for key in keys)

    purged_batch = storage.quarantine(keys, uuid4())
    storage.purge(purged_batch)
    assert all(not storage.exists(key) for key in keys)
    assert all(not (tmp_path / entry.quarantine_key).exists() for entry in purged_batch.entries)


def test_local_storage_restore_validates_the_whole_batch_before_moving(tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path)
    keys = [object_storage_key(uuid4(), uuid4(), uuid4()) for _ in range(2)]
    for key in keys:
        storage.commit(storage.stage(BytesIO(b"content"), max_bytes=10), key)
    batch = storage.quarantine(keys, uuid4())
    (tmp_path / batch.entries[0].quarantine_key).unlink()

    with pytest.raises(FileNotFoundError):
        storage.restore(batch)

    assert all(not storage.exists(key) for key in keys)
    assert (tmp_path / batch.entries[1].quarantine_key).is_file()


def test_local_storage_discovers_durable_quarantine_batches(tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path)
    keys = [object_storage_key(uuid4(), uuid4(), uuid4()) for _ in range(2)]
    for key in keys:
        storage.commit(storage.stage(BytesIO(b"content"), max_bytes=10), key)
    expected = storage.quarantine(keys, uuid4())

    discovered = storage.list_quarantine_batches()

    assert len(discovered) == 1
    assert discovered[0].token == expected.token
    assert set(discovered[0].entries) == set(expected.entries)


def test_local_storage_purge_rejects_a_forged_quarantine_path(tmp_path: Path):
    storage = LocalDocumentStorage(tmp_path / "vault")
    outside = tmp_path / "outside"
    outside.write_bytes(b"keep")
    token = uuid4()
    forged = QuarantineBatch(
        token=token,
        entries=(
            QuarantinedObject(
                original_key=object_storage_key(uuid4(), uuid4(), uuid4()),
                quarantine_key="../outside",
            ),
        ),
    )

    with pytest.raises(InvalidStorageKey):
        storage.purge(forged)

    assert outside.read_bytes() == b"keep"


@pytest.mark.parametrize(
    "name",
    [
        "",
        "   ",
        ".",
        "..",
        "../plano.pdf",
        r"carpeta\plano.pdf",
        "plano.pdf.exe",
        "modelo.rvt.ps1",
        "CON.pdf",
        "nul",
        f"{'a' * 252}.pdf",
    ],
)
def test_filename_policy_rejects_unsafe_names(name: str):
    with pytest.raises(DocumentNameError):
        validate_document_name(name)


def test_filename_policy_normalizes_unicode_case_and_spaces():
    assert validate_document_name("  Planta   BAJA.PDF  ") == "Planta BAJA.PDF"
    assert normalized_name_key("  PLAN\u0303O   Final.PDF ") == normalized_name_key(
        "PLA\u00d1O FINAL.pdf"
    )


@pytest.mark.parametrize(
    ("filename", "media_type", "sample", "expected"),
    [
        ("memoria.pdf", "application/pdf", b"%PDF-1.7\n", "pdf"),
        ("foto.png", "image/png", b"\x89PNG\r\n\x1a\nrest", "image"),
        ("foto.jpg", "image/jpeg", b"\xff\xd8\xff\xe0rest", "image"),
        ("foto.webp", "image/webp", b"RIFF\x10\x00\x00\x00WEBPrest", "image"),
        ("foto.gif", "image/gif", b"GIF89arest", "image"),
        ("notas.txt", "text/plain", "Texto de obra".encode(), "text"),
        ("modelo.rvt", "application/octet-stream", b"binary", None),
        ("vector.svg", "image/svg+xml", b"<svg></svg>", None),
        ("falso.pdf", "application/pdf", b"not a pdf", None),
        ("falso.png", "image/png", b"not a png", None),
        ("binario.txt", "text/plain", b"\x00\xff\x00", None),
    ],
)
def test_preview_policy_verifies_safe_content(
    filename: str,
    media_type: str,
    sample: bytes,
    expected: str | None,
):
    assert detected_preview_kind(filename, media_type, sample) == expected


def test_document_settings_have_safe_local_defaults():
    settings = Settings(_env_file=None)

    assert settings.document_storage_root == "/data/project-files"
    assert settings.document_max_file_bytes == 2_147_483_648
    assert settings.document_trash_retention_days == 30
    assert settings.document_zip_max_selection == 2_000
    assert settings.document_zip_max_revisions == 5_000
    assert settings.document_zip_max_bytes == 8 * 1024 * 1024 * 1024
