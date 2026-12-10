"""Authentication and identity API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from nexus_common.enums import Role
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class RegisterRequest(_Base):
    email: EmailStr = Field(description="Work email address")
    password: str = Field(min_length=12, max_length=128, description="Account password")
    full_name: str = Field(min_length=2, max_length=120)
    organization_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=120,
        description="Creates a new organization with the caller as organization admin",
    )
    workspace_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=120,
        description="Creates an initial workspace inside the organization",
    )


class LoginRequest(_Base):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(_Base):
    refresh_token: str = Field(min_length=20, max_length=4096)


class LogoutRequest(_Base):
    refresh_token: str | None = Field(default=None, max_length=4096)


class ChangePasswordRequest(_Base):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)


class TokenPair(_Base):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Access-token lifetime in seconds")


class UserRead(_Base):
    id: UUID
    email: EmailStr
    full_name: str
    is_active: bool
    is_verified: bool
    created_at: datetime
    last_login_at: datetime | None = None


class OrganizationRead(_Base):
    id: UUID
    name: str
    slug: str
    created_at: datetime


class WorkspaceRead(_Base):
    id: UUID
    organization_id: UUID
    name: str
    slug: str
    description: str | None = None
    created_at: datetime


class MembershipRead(_Base):
    id: UUID
    user_id: UUID
    organization_id: UUID
    workspace_id: UUID | None = None
    role: Role
    created_at: datetime


class MeResponse(_Base):
    user: UserRead
    organization: OrganizationRead
    workspace: WorkspaceRead | None = None
    membership: MembershipRead
    permissions: list[str] = Field(default_factory=list, description="Effective permissions")


class RegisterResponse(_Base):
    user: UserRead
    organization: OrganizationRead
    workspace: WorkspaceRead | None = None
    tokens: TokenPair


class InviteMemberRequest(_Base):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    role: Role = Role.MEMBER
    workspace_id: UUID | None = None
    password: str | None = Field(
        default=None,
        min_length=12,
        max_length=128,
        description="Optional initial password. When omitted the member is created inactive.",
    )


class MemberRead(_Base):
    user: UserRead
    membership: MembershipRead
