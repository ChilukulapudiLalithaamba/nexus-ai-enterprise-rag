"""Security utilities: passwords, JWT, RBAC and tenant context."""

from nexus_common.enums import Permission, Role

from nexus_security.jwt import IssuedToken, JwtService, TokenPayload
from nexus_security.passwords import (
    PASSWORD_POLICY_DESCRIPTION,
    PasswordHasher,
    hash_password,
    password_needs_rehash,
    validate_password_strength,
    verify_password,
)
from nexus_security.permissions import (
    has_permission,
    permissions_for,
    require_minimum_role,
    require_permission,
)
from nexus_security.tenant import (
    TenantContext,
    get_current_tenant,
    get_optional_tenant,
    reset_current_tenant,
    set_current_tenant,
    tenant_scope,
)

__all__ = [
    "PASSWORD_POLICY_DESCRIPTION",
    "IssuedToken",
    "JwtService",
    "PasswordHasher",
    "Permission",
    "Role",
    "TenantContext",
    "TokenPayload",
    "get_current_tenant",
    "get_optional_tenant",
    "has_permission",
    "hash_password",
    "password_needs_rehash",
    "permissions_for",
    "require_minimum_role",
    "require_permission",
    "reset_current_tenant",
    "set_current_tenant",
    "tenant_scope",
    "validate_password_strength",
    "verify_password",
]
