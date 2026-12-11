"""Authorization rules: role → permission mapping and checks."""

from __future__ import annotations

from functools import lru_cache

from nexus_common.enums import Permission, Role
from nexus_common.exceptions import PermissionDeniedError

_WORKSPACE_MEMBER_PERMISSIONS: frozenset[Permission] = frozenset(
    {
        Permission.ORG_READ,
        Permission.WORKSPACE_READ,
        Permission.DOCUMENT_READ,
        Permission.SEARCH_EXECUTE,
        Permission.CHAT_EXECUTE,
        Permission.CHAT_READ,
        Permission.EVALUATION_READ,
        Permission.AGENT_READ,
    }
)

_ROLE_PERMISSIONS: dict[Role, frozenset[Permission]] = {
    Role.SUPER_ADMIN: frozenset(Permission),
    Role.ORG_ADMIN: frozenset(
        {
            *_WORKSPACE_MEMBER_PERMISSIONS,
            Permission.ORG_UPDATE,
            Permission.ORG_MANAGE_MEMBERS,
            Permission.WORKSPACE_CREATE,
            Permission.WORKSPACE_UPDATE,
            Permission.WORKSPACE_DELETE,
            Permission.DOCUMENT_CREATE,
            Permission.DOCUMENT_DELETE,
            Permission.DOCUMENT_INGEST,
            Permission.EVALUATION_RUN,
            Permission.AUDIT_READ,
            Permission.AGENT_RUN,
            Permission.APPROVAL_DECIDE,
        }
    ),
    Role.WORKSPACE_ADMIN: frozenset(
        {
            *_WORKSPACE_MEMBER_PERMISSIONS,
            Permission.WORKSPACE_UPDATE,
            Permission.DOCUMENT_CREATE,
            Permission.DOCUMENT_DELETE,
            Permission.DOCUMENT_INGEST,
            Permission.EVALUATION_RUN,
            Permission.AUDIT_READ,
            Permission.AGENT_RUN,
            Permission.APPROVAL_DECIDE,
        }
    ),
    Role.MEMBER: frozenset(
        {
            *_WORKSPACE_MEMBER_PERMISSIONS,
            Permission.DOCUMENT_CREATE,
            Permission.AGENT_RUN,
        }
    ),
    # A viewer can read and ask questions but cannot upload or delete documents.
    Role.VIEWER: frozenset(_WORKSPACE_MEMBER_PERMISSIONS),
}


@lru_cache(maxsize=len(Role) + 1)
def permissions_for(role: Role) -> frozenset[Permission]:
    """Return the effective permission set of *role*."""
    return _ROLE_PERMISSIONS.get(role, frozenset())


def has_permission(role: Role, permission: Permission) -> bool:
    return permission in permissions_for(role)


def has_any_permission(role: Role, *permissions: Permission) -> bool:
    granted = permissions_for(role)
    return any(permission in granted for permission in permissions)


def require_permission(role: Role, permission: Permission) -> None:
    """Raise :class:`PermissionDeniedError` when *role* lacks *permission*."""
    if not has_permission(role, permission):
        raise PermissionDeniedError(
            f"Role '{role.value}' does not have the '{permission.value}' permission.",
            details={"required_permission": permission.value, "role": role.value},
        )


def require_minimum_role(role: Role, minimum: Role) -> None:
    if role.rank < minimum.rank:
        raise PermissionDeniedError(
            f"Role '{role.value}' is below the required role '{minimum.value}'.",
            details={"required_role": minimum.value, "role": role.value},
        )


def role_allows(role: Role, permission: Permission) -> bool:
    """Alias kept for readability at call sites."""
    return has_permission(role, permission)


__all__ = [
    "has_any_permission",
    "has_permission",
    "permissions_for",
    "require_minimum_role",
    "require_permission",
    "role_allows",
]
