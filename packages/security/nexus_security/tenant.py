"""Request-scoped tenant context.

The API gateway resolves the caller once (token → membership → tenant context)
and stores it in a context variable. Services read it for authorization and
tenant isolation; they never trust tenant identifiers from a request body.
"""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass
from uuid import UUID

from nexus_common.enums import Permission, Role
from nexus_common.exceptions import AuthenticationError, PermissionDeniedError

from nexus_security.permissions import has_permission, require_permission


@dataclass(frozen=True)
class TenantContext:
    """Identity of the caller plus the tenant they act inside."""

    user_id: UUID
    email: str
    organization_id: UUID
    workspace_id: UUID | None
    role: Role

    def require(self, permission: Permission) -> None:
        require_permission(self.role, permission)

    def allows(self, permission: Permission) -> bool:
        return has_permission(self.role, permission)

    def assert_workspace_access(self, workspace_id: UUID) -> None:
        """Reject cross-workspace access attempts.

        A token bound to one workspace cannot reach another workspace in the same
        organization. An organization-wide token (``workspace_id is None``) may
        act on any workspace of the organization, but the caller must still check
        ``workspace.organization_id == tenant.organization_id``.
        """
        if self.workspace_id is not None and workspace_id != self.workspace_id:
            raise PermissionDeniedError(
                "This workspace is outside your access scope.",
                details={"workspace_id": str(workspace_id)},
            )

    def assert_organization_access(self, organization_id: UUID) -> None:
        """Reject cross-tenant access attempts."""
        if organization_id != self.organization_id:
            raise PermissionDeniedError("This organization is outside your access scope.")

    def as_dict(self) -> dict[str, str | None]:
        return {
            "user_id": str(self.user_id),
            "email": self.email,
            "organization_id": str(self.organization_id),
            "workspace_id": str(self.workspace_id) if self.workspace_id else None,
            "role": self.role.value,
        }


_current_tenant: ContextVar[TenantContext | None] = ContextVar(
    "nexus_current_tenant", default=None
)


def set_current_tenant(context: TenantContext) -> Token[TenantContext | None]:
    return _current_tenant.set(context)


def reset_current_tenant(token: Token[TenantContext | None]) -> None:
    _current_tenant.reset(token)


def get_current_tenant() -> TenantContext:
    context = _current_tenant.get()
    if context is None:
        raise AuthenticationError("No authenticated tenant context is available.")
    return context


def get_optional_tenant() -> TenantContext | None:
    return _current_tenant.get()


@contextmanager
def tenant_scope(context: TenantContext):
    """Temporarily bind *context* (used by background jobs and tests)."""
    token = set_current_tenant(context)
    try:
        yield context
    finally:
        reset_current_tenant(token)


__all__ = [
    "TenantContext",
    "get_current_tenant",
    "get_optional_tenant",
    "reset_current_tenant",
    "set_current_tenant",
    "tenant_scope",
]
