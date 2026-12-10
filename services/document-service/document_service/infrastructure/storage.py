"""Secure storage abstraction with a local-filesystem adapter.

Only the local adapter ships with the foundation. Object storage (S3/MinIO) can
be added later behind the same protocol. Files are written atomically and keys
are validated so a crafted filename can never escape the storage root.
"""

from __future__ import annotations

import asyncio
import os
import re
import tempfile
from pathlib import Path
from typing import Protocol

from nexus_common.exceptions import NotFoundError, ValidationError

_SAFE_SEGMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class StorageBackend(Protocol):
    async def save(self, key: str, data: bytes) -> str: ...
    async def read(self, key: str) -> bytes: ...
    async def exists(self, key: str) -> bool: ...
    async def delete(self, key: str) -> None: ...
    async def size(self, key: str) -> int: ...


def validate_key(key: str) -> str:
    """Reject traversal, absolute paths and empty segments."""
    if not key or key.startswith(("/", "\\")) or ".." in key:
        raise ValidationError("Invalid storage key.")
    segments = key.replace("\\", "/").split("/")
    for segment in segments:
        if not _SAFE_SEGMENT.match(segment):
            raise ValidationError(
                "Invalid storage key segment.", details={"segment": segment[:64]}
            )
    return "/".join(segments)


class LocalFileStorage:
    """Stores blobs under ``base_path`` using relative keys."""

    def __init__(self, base_path: str | Path) -> None:
        self.base_path = Path(base_path).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def _resolve(self, key: str) -> Path:
        safe_key = validate_key(key)
        candidate = (self.base_path / safe_key).resolve()
        if not candidate.is_relative_to(self.base_path):
            raise ValidationError("Invalid storage key.")
        return candidate

    async def save(self, key: str, data: bytes) -> str:
        target = self._resolve(key)
        target.parent.mkdir(parents=True, exist_ok=True)

        def _write() -> None:
            # Atomic replace: a crash never leaves a half-written document.
            fd, temp_name = tempfile.mkstemp(dir=target.parent, prefix=".upload-")
            try:
                with os.fdopen(fd, "wb") as handle:
                    handle.write(data)
                    handle.flush()
                    os.fsync(handle.fileno())
                os.replace(temp_name, target)
            except BaseException:
                Path(temp_name).unlink(missing_ok=True)
                raise

        await asyncio.to_thread(_write)
        return validate_key(key)

    async def read(self, key: str) -> bytes:
        target = self._resolve(key)
        if not target.is_file():
            raise NotFoundError("The stored document file was not found.")

        def _read() -> bytes:
            return target.read_bytes()

        return await asyncio.to_thread(_read)

    async def exists(self, key: str) -> bool:
        return await asyncio.to_thread(self._resolve(key).is_file)

    async def size(self, key: str) -> int:
        target = self._resolve(key)
        if not await asyncio.to_thread(target.is_file):
            raise NotFoundError("The stored document file was not found.")
        return await asyncio.to_thread(lambda: target.stat().st_size)

    async def delete(self, key: str) -> None:
        target = self._resolve(key)
        await asyncio.to_thread(target.unlink, True)


class InMemoryStorage:
    """Test adapter (also useful for dry runs)."""

    def __init__(self) -> None:
        self._objects: dict[str, bytes] = {}

    async def save(self, key: str, data: bytes) -> str:
        self._objects[validate_key(key)] = data
        return key

    async def read(self, key: str) -> bytes:
        try:
            return self._objects[validate_key(key)]
        except KeyError as exc:
            raise NotFoundError("The stored document file was not found.") from exc

    async def exists(self, key: str) -> bool:
        return validate_key(key) in self._objects

    async def size(self, key: str) -> int:
        return len(await self.read(key))

    async def delete(self, key: str) -> None:
        self._objects.pop(validate_key(key), None)


__all__ = ["InMemoryStorage", "LocalFileStorage", "StorageBackend", "validate_key"]
