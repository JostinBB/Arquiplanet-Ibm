from __future__ import annotations

import re
import unicodedata
from pathlib import PurePath
from typing import Literal


_BLOCKED_EXTENSIONS = {
    ".bat", ".cmd", ".com", ".dll", ".exe", ".hta", ".htm", ".html",
    ".jar", ".js", ".mht", ".msi", ".ps1", ".scr", ".sh", ".vbs",
}
_WINDOWS_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{index}" for index in range(1, 10)),
    *(f"lpt{index}" for index in range(1, 10)),
}
_TEXT_EXTENSIONS = {".csv", ".json", ".log", ".md", ".txt", ".xml"}
_WHITESPACE = re.compile(r"\s+")


class DocumentNameError(ValueError):
    pass


def validate_document_name(value: str) -> str:
    if not isinstance(value, str):
        raise DocumentNameError("Document name must be text")
    normalized = unicodedata.normalize("NFKC", value)
    if any(unicodedata.category(character) == "Cc" for character in normalized):
        raise DocumentNameError("Document name contains control characters")
    if "/" in normalized or "\\" in normalized:
        raise DocumentNameError("Document name cannot contain path separators")
    normalized = _WHITESPACE.sub(" ", normalized).strip()
    if normalized in {"", ".", ".."} or normalized.endswith((".", " ")):
        raise DocumentNameError("Document name is empty or reserved")
    if len(normalized) > 255:
        raise DocumentNameError("Document name is too long")
    stem = normalized.split(".", 1)[0].casefold()
    if stem in _WINDOWS_RESERVED:
        raise DocumentNameError("Document name is reserved")
    suffix = PurePath(normalized).suffix.casefold()
    if suffix in _BLOCKED_EXTENSIONS:
        raise DocumentNameError("Document type is blocked")
    return normalized


def normalized_name_key(value: str) -> str:
    return validate_document_name(value).casefold()


def detected_preview_kind(
    filename: str,
    media_type: str | None,
    sample: bytes,
) -> Literal["pdf", "image", "text"] | None:
    del media_type
    try:
        safe_name = validate_document_name(filename)
    except DocumentNameError:
        return None
    extension = PurePath(safe_name).suffix.casefold()
    if extension == ".pdf" and sample.startswith(b"%PDF-"):
        return "pdf"
    if extension == ".png" and sample.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image"
    if extension in {".jpg", ".jpeg"} and sample.startswith(b"\xff\xd8\xff"):
        return "image"
    if extension == ".gif" and sample.startswith((b"GIF87a", b"GIF89a")):
        return "image"
    if extension == ".webp" and len(sample) >= 12 and sample[:4] == b"RIFF" and sample[8:12] == b"WEBP":
        return "image"
    if extension not in _TEXT_EXTENSIONS or b"\x00" in sample:
        return None
    try:
        decoded = sample.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if any(unicodedata.category(character) == "Cc" and character not in "\t\r\n" for character in decoded):
        return None
    return "text"
