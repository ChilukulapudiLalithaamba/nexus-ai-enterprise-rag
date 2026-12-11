"""Upload validation: extension allowlist, size limit, magic bytes, hashing.

Content-type headers are client-controlled, so the file signature is checked
too. A ``.pdf`` whose bytes are not a PDF is rejected.
"""

from __future__ import annotations

import hashlib
import io
import json
import zipfile
from dataclasses import dataclass
from pathlib import Path

from nexus_common.exceptions import (
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    ValidationError,
)

#: extension → canonical mime type
SUPPORTED_EXTENSIONS: dict[str, str] = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
    ".csv": "text/csv",
    ".html": "text/html",
    ".htm": "text/html",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".json": "application/json",
}

#: mime types a client may send for a given extension (the first is canonical)
ACCEPTED_CONTENT_TYPES: dict[str, tuple[str, ...]] = {
    ".pdf": ("application/pdf", "application/x-pdf"),
    ".docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
        "application/zip",
        "application/octet-stream",
    ),
    ".txt": ("text/plain", "application/octet-stream"),
    ".md": ("text/markdown", "text/plain", "application/octet-stream"),
    ".markdown": ("text/markdown", "text/plain", "application/octet-stream"),
    ".csv": ("text/csv", "application/csv", "text/plain", "application/octet-stream"),
    ".html": ("text/html", "application/xhtml+xml", "text/plain", "application/octet-stream"),
    ".htm": ("text/html", "application/xhtml+xml", "text/plain", "application/octet-stream"),
    ".xlsx": (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
        "application/octet-stream",
    ),
    ".pptx": (
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/zip",
        "application/octet-stream",
    ),
    ".json": ("application/json", "text/plain", "application/octet-stream"),
}

MAX_FILENAME_LENGTH = 255


@dataclass(frozen=True)
class ValidatedUpload:
    filename: str
    extension: str
    mime_type: str
    size_bytes: int
    sha256: str
    data: bytes

    @property
    def title(self) -> str:
        return Path(self.filename).stem[:300] or self.filename[:300]


def _looks_like_text(data: bytes) -> bool:
    if not data:
        return False
    if b"\x00" in data[:4096]:
        return False
    sample = data[:8192]
    try:
        sample.decode("utf-8")
        return True
    except UnicodeDecodeError:
        # UTF-16 documents are valid text but contain NUL bytes; accept if the
        # decoded ratio of printable characters is high.
        try:
            decoded = sample.decode("utf-16")
        except UnicodeDecodeError:
            return False
        printable = sum(1 for char in decoded if char.isprintable() or char in "\r\n\t")
        return printable / max(1, len(decoded)) > 0.9


class UploadValidator:
    def __init__(
        self,
        *,
        max_bytes: int = 25 * 1024 * 1024,
        allowed_extensions: tuple[str, ...] | None = None,
    ) -> None:
        self.max_bytes = max_bytes
        self.allowed = tuple(
            "." + ext.lstrip(".").lower()
            for ext in (allowed_extensions or tuple(SUPPORTED_EXTENSIONS))
        )

    def validate(self, filename: str, content_type: str | None, data: bytes) -> ValidatedUpload:
        safe_name = self._validate_filename(filename)
        extension = Path(safe_name).suffix.lower()

        if extension not in self.allowed:
            raise UnsupportedMediaTypeError(
                f"File type '{extension or 'unknown'}' is not supported.",
                details={"allowed": list(self.allowed)},
            )

        if not data:
            raise ValidationError("The uploaded file is empty.")

        if len(data) > self.max_bytes:
            raise PayloadTooLargeError(
                f"The file exceeds the {self.max_bytes // (1024 * 1024)} MB limit.",
                details={"max_bytes": self.max_bytes, "size_bytes": len(data)},
            )

        normalized_type = (content_type or "").split(";")[0].strip().lower()
        accepted = ACCEPTED_CONTENT_TYPES[extension]
        if normalized_type and normalized_type not in accepted:
            raise UnsupportedMediaTypeError(
                "The declared content type does not match the file extension.",
                details={"content_type": normalized_type, "extension": extension},
            )

        self._verify_signature(extension, data)

        return ValidatedUpload(
            filename=safe_name,
            extension=extension,
            mime_type=SUPPORTED_EXTENSIONS[extension],
            size_bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            data=data,
        )

    @staticmethod
    def _validate_filename(filename: str) -> str:
        candidate = (filename or "").strip().replace("\\", "/").split("/")[-1]
        if not candidate or candidate in {".", ".."}:
            raise ValidationError("A file name is required.")
        if len(candidate) > MAX_FILENAME_LENGTH:
            raise ValidationError("The file name is too long.")
        if any(char in candidate for char in ('"', "\x00", "\n", "\r")):
            raise ValidationError("The file name contains unsupported characters.")
        return candidate

    @staticmethod
    def _check_zip_bomb(archive: zipfile.ZipFile, data: bytes) -> None:
        members = archive.infolist()
        if len(members) > 1000:
            raise UnsupportedMediaTypeError(
                "The archive contains too many entries.", details={"members": len(members)}
            )
        total_uncompressed = 0
        for info in members:
            if info.filename.startswith(("/", "\\")) or ".." in info.filename.split("/"):
                raise UnsupportedMediaTypeError("The archive contains an unsafe path.")
            total_uncompressed += info.file_size
            if info.file_size > 100 * 1024 * 1024:
                raise UnsupportedMediaTypeError("An archive member is too large.")
        if total_uncompressed > 200 * 1024 * 1024:
            raise UnsupportedMediaTypeError(
                "The archive expands to more than the allowed size.",
                details={"expanded_bytes": total_uncompressed},
            )
        if len(data) > 0 and total_uncompressed / max(1, len(data)) > 200:
            raise UnsupportedMediaTypeError("The archive compression ratio is suspicious.")

    @staticmethod
    def _verify_signature(extension: str, data: bytes) -> None:
        if extension == ".pdf":
            if not data.lstrip()[:5].startswith(b"%PDF-"):
                raise UnsupportedMediaTypeError(
                    "The file does not have a valid PDF signature.",
                    details={"expected": "%PDF-"},
                )
            return

        if extension in (".docx", ".xlsx", ".pptx"):
            if not data[:2] == b"PK":
                raise UnsupportedMediaTypeError("The file is not a valid Office archive.")
            required = {
                ".docx": "word/document.xml",
                ".xlsx": "xl/workbook.xml",
                ".pptx": "ppt/presentation.xml",
            }[extension]
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    UploadValidator._check_zip_bomb(archive, data)
                    names = set(archive.namelist())
            except zipfile.BadZipFile as exc:
                raise UnsupportedMediaTypeError(
                    "The Office archive is corrupted."
                ) from exc
            except (ValidationError, UnsupportedMediaTypeError):
                raise
            if required not in names:
                raise UnsupportedMediaTypeError(
                    "The archive does not contain the expected Office document."
                )
            return

        if extension == ".json":
            if not _looks_like_text(data):
                raise UnsupportedMediaTypeError(
                    "The file does not contain readable JSON.", details={"extension": extension}
                )
            try:
                json.loads(data.decode("utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise UnsupportedMediaTypeError(
                    "The file is not valid JSON.", details={"error": str(exc)[:200]}
                ) from exc
            return

        # Text formats
        if not _looks_like_text(data):
            raise UnsupportedMediaTypeError(
                "The file does not contain readable text.", details={"extension": extension}
            )
        if extension in (".html", ".htm"):
            decoded = data[:4096].decode("utf-8", errors="ignore").lower()
            if "<" not in decoded:
                raise UnsupportedMediaTypeError(
                    "The file does not look like HTML markup."
                )


__all__ = [
    "ACCEPTED_CONTENT_TYPES",
    "SUPPORTED_EXTENSIONS",
    "UploadValidator",
    "ValidatedUpload",
]
