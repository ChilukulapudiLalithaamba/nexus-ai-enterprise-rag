"""Consistent response envelopes for the public API.

Success::

    {"success": true, "data": {...}, "meta": {"request_id": "...", "duration_ms": 3.1}}

Failure::

    {"success": false, "error": {"code": "...", "message": "...", "details": null},
     "meta": {"request_id": "..."}}
"""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ResponseMeta(BaseModel):
    request_id: str | None = Field(default=None, description="Server request identifier")
    correlation_id: str | None = Field(default=None, description="Client correlation identifier")
    duration_ms: float | None = Field(default=None, description="Server processing time")


class ApiResponse(BaseModel, Generic[T]):
    success: bool = True
    data: T | None = None
    meta: ResponseMeta | None = None


class ErrorBody(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ApiError(BaseModel):
    success: bool = False
    error: ErrorBody
    meta: ResponseMeta | None = None
