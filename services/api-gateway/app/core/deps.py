"""FastAPI dependencies (dependency injection and tenant resolution)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import Depends, Header, Query, Request
from nexus_common.exceptions import AppError, AuthenticationError
from nexus_common.pagination import PageParams
from nexus_observability.logging import get_logger
from nexus_security.tenant import (
    TenantContext,
    reset_current_tenant,
    set_current_tenant,
)

from app.core.container import Container

logger = get_logger(__name__)


@dataclass(frozen=True)
class ClientMeta:
    ip_address: str | None
    user_agent: str | None


def get_container(request: Request) -> Container:
    container = getattr(request.app.state, "container", None)
    if container is None:  # pragma: no cover - startup guarantees this
        raise RuntimeError("Application container is not initialised.")
    return container


def get_client_meta(request: Request) -> ClientMeta:
    client = request.client.host if request.client else None
    return ClientMeta(
        ip_address=client,
        user_agent=request.headers.get("user-agent", "")[:255] or None,
    )


def pagination(
    page: int = Query(default=1, ge=1, le=10_000),
    size: int = Query(default=20, ge=1, le=100),
) -> PageParams:
    return PageParams(page=page, size=size)


def _bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise AuthenticationError("An Authorization header with a bearer token is required.")
    parts = authorization.split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AuthenticationError("The Authorization header must use the Bearer scheme.")
    return parts[1].strip()


async def get_optional_tenant(
    request: Request,
    container: Container = Depends(get_container),
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> AsyncIterator[TenantContext | None]:
    """Resolve the tenant when a valid token is present, else ``None``.

    Used by logout, which must work for an expired access token as long as the
    refresh token is valid. The tenant context is always reset afterwards, so a
    request can never leak its identity into the next one.
    """
    tenant: TenantContext | None = None
    if authorization:
        try:
            tenant = await container.identity.resolve_tenant(_bearer_token(authorization))
        except AppError as exc:
            logger.info(
                "optional tenant resolution failed",
                extra={"path": request.url.path, "error_code": exc.code},
            )
        except Exception:  # pragma: no cover - defensive
            logger.warning(
                "optional tenant resolution raised", extra={"path": request.url.path}
            )

    if tenant is None:
        yield None
        return

    context_token = set_current_tenant(tenant)
    try:
        yield tenant
    finally:
        reset_current_tenant(context_token)


async def get_tenant(
    request: Request,
    container: Container = Depends(get_container),
    authorization: str | None = Header(default=None, alias="Authorization"),
    workspace_header: str | None = Header(default=None, alias="X-Workspace-ID"),
) -> AsyncIterator[TenantContext]:
    """Validate the access token and bind the caller's tenant context."""
    from uuid import UUID

    from nexus_common.ids import is_uuid

    token = _bearer_token(authorization)
    requested_workspace = None
    if workspace_header:
        if not is_uuid(workspace_header):
            raise AuthenticationError("The X-Workspace-ID header must be a UUID.")
        requested_workspace = UUID(workspace_header)

    tenant = await container.identity.resolve_tenant(
        token, requested_workspace_id=requested_workspace
    )
    context_token = set_current_tenant(tenant)
    try:
        yield tenant
    finally:
        reset_current_tenant(context_token)


__all__ = [
    "ClientMeta",
    "get_client_meta",
    "get_container",
    "get_optional_tenant",
    "get_tenant",
    "pagination",
]
