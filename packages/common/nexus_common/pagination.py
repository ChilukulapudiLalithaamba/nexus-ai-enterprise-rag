"""Pagination primitives."""

from __future__ import annotations

from math import ceil
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

from nexus_common.exceptions import ValidationError

T = TypeVar("T")

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 20


class PageParams(BaseModel):
    """Validated pagination query parameters."""

    page: int = Field(default=1, ge=1, le=10_000)
    size: int = Field(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size

    @property
    def limit(self) -> int:
        return self.size


class Page(BaseModel, Generic[T]):
    items: list[T] = Field(default_factory=list)
    page: int = 1
    size: int = DEFAULT_PAGE_SIZE
    total: int = 0
    pages: int = 0

    @classmethod
    def build(cls, items: list[T], *, page: int, size: int, total: int) -> Page[T]:
        if size < 1:
            raise ValidationError("Page size must be at least 1.")
        return cls(items=items, page=page, size=size, total=total, pages=ceil(total / size))
