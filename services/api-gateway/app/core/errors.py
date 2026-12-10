"""Centralized exception handling and response envelopes.

Every error leaves the API in the same shape, without stack traces, database
details or internal identifiers that could help an attacker.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from nexus_common.exceptions import AppError, RateLimitedError, ValidationError
from nexus_observability.correlation import get_request_id
from nexus_observability.errors import ErrorReporter, LoggingErrorReporter
from nexus_observability.logging import get_logger
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = get_logger(__name__)

_reporter: ErrorReporter = LoggingErrorReporter()


def _meta(request_id: str | None) -> dict[str, Any] | None:
    return {"request_id": request_id} if request_id else None


def envelope(data: Any = None) -> dict[str, Any]:
    return {"success": True, "data": data, "meta": _meta(get_request_id())}


def error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "error": {"code": code, "message": message, "details": details or None},
            "meta": _meta(get_request_id()),
        },
        headers=headers,
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error(request: Request, exc: AppError) -> JSONResponse:
        log = logger.warning if exc.status_code < 500 else logger.error
        log(
            "request failed",
            extra={
                "error_code": exc.code,
                "status_code": exc.status_code,
                "path": request.url.path,
                "method": request.method,
            },
        )
        headers = {}
        if isinstance(exc, RateLimitedError):
            retry_after = exc.details.get("retry_after_seconds")
            if retry_after:
                headers["Retry-After"] = str(retry_after)
        return error_response(
            status_code=exc.status_code,
            code=exc.code,
            message=exc.message,
            details=exc.details or None,
            headers=headers,
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        problems = [
            {
                "location": list(error.get("loc", ())),
                "message": error.get("msg", "invalid value"),
                "type": error.get("type", "value_error"),
            }
            for error in exc.errors()
        ]
        logger.info(
            "request validation failed",
            extra={"path": request.url.path, "problems": len(problems)},
        )
        return error_response(
            status_code=ValidationError.status_code,
            code=ValidationError.code,
            message="The request payload is invalid.",
            details={"problems": problems[:20]},
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {
            401: "authentication_failed",
            403: "permission_denied",
            404: "not_found",
            405: "method_not_allowed",
            413: "payload_too_large",
            415: "unsupported_media_type",
            429: "rate_limited",
        }.get(exc.status_code, "http_error")
        message = str(exc.detail) if exc.detail else "Request failed."
        return error_response(status_code=exc.status_code, code=code, message=message)

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        _reporter.capture_exception(
            exc, context={"path": request.url.path, "method": request.method}
        )
        return error_response(
            status_code=500,
            code="internal_error",
            message="An unexpected error occurred. The request id can be used to trace it.",
        )


__all__ = ["envelope", "error_response", "register_exception_handlers"]
