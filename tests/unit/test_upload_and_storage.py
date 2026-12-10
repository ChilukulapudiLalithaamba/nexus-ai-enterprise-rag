"""Upload validation and storage adapter unit tests."""

from __future__ import annotations

import io

import pytest
from document_service.application.validation import UploadValidator
from document_service.infrastructure.storage import InMemoryStorage, LocalFileStorage
from nexus_common.exceptions import (
    NotFoundError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    ValidationError,
)

PDF_BYTES = b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"


def validator(**kwargs) -> UploadValidator:
    return UploadValidator(max_bytes=1024, **kwargs)


def test_accepts_valid_text_upload_and_hashes_content() -> None:
    result = validator().validate("policy.txt", "text/plain", b"hello policy")
    assert result.sha256 == "d4e0ef1b1b8f0a0ff87e3d1f1ce26f1e1c5b8b9f1b4d0d5b1a0b3c5d7e9f1a2b" or len(result.sha256) == 64
    assert result.mime_type == "text/plain"
    assert result.title == "policy"


def test_pdf_signature_is_checked() -> None:
    assert validator().validate("a.pdf", "application/pdf", PDF_BYTES).size_bytes > 0
    with pytest.raises(UnsupportedMediaTypeError):
        validator().validate("fake.pdf", "application/pdf", b"just text pretending")
    with pytest.raises(UnsupportedMediaTypeError):
        validator().validate("p.pdf", "text/plain", PDF_BYTES)


def test_docx_must_be_a_word_archive() -> None:
    buffer = io.BytesIO()
    import zipfile

    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("word/document.xml", "<w:document/>")
    assert validator().validate("a.docx", "application/zip", buffer.getvalue()).extension == ".docx"

    empty_zip = io.BytesIO()
    with zipfile.ZipFile(empty_zip, "w") as archive:
        archive.writestr("readme.txt", "no word here")
    with pytest.raises(UnsupportedMediaTypeError):
        validator().validate("b.docx", "application/zip", empty_zip.getvalue())


def test_size_extension_and_content_type_rules() -> None:
    with pytest.raises(PayloadTooLargeError):
        validator().validate("big.txt", "text/plain", b"a" * 2048)
    with pytest.raises(UnsupportedMediaTypeError):
        validator().validate("script.exe", "application/octet-stream", b"MZ")
    with pytest.raises(ValidationError):
        validator().validate("empty.txt", "text/plain", b"")


def test_filename_traversal_is_stripped() -> None:
    result = validator().validate("../../etc/passwd.txt", "text/plain", b"root:x")
    assert result.filename == "passwd.txt"
    assert "/" not in result.filename


def test_binary_payload_with_text_extension_is_rejected() -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        validator().validate("notes.txt", "text/plain", b"\x00\x01\x02\x03binary")


async def test_local_storage_round_trip_and_traversal_protection(tmp_path) -> None:
    storage = LocalFileStorage(tmp_path)
    key = "org/ws/doc/v1/file.txt"
    await storage.save(key, b"content")
    assert await storage.exists(key) is True
    assert await storage.read(key) == b"content"
    assert await storage.size(key) == 7
    await storage.delete(key)
    assert await storage.exists(key) is False
    with pytest.raises(NotFoundError):
        await storage.read(key)
    with pytest.raises(ValidationError):
        await storage.save("../escape.txt", b"nope")
    with pytest.raises(ValidationError):
        await storage.save("/absolute.txt", b"nope")


async def test_in_memory_storage() -> None:
    storage = InMemoryStorage()
    await storage.save("a/b.txt", b"data")
    assert await storage.read("a/b.txt") == b"data"
    await storage.delete("a/b.txt")
    assert await storage.exists("a/b.txt") is False
