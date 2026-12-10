"""Authentication and identity API contracts (v1)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from nexus_common.enums import Role
from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator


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


class ForgotPasswordRequest(_Base):
    email: EmailStr = Field(description="Account email address")


class ResetPasswordRequest(_Base):
    token: str | None = Field(default=None, min_length=20, max_length=4096, description="Password reset token")
    reset_token: str | None = Field(default=None, min_length=20, max_length=4096, description="Password reset token")
    new_password: str = Field(min_length=12, max_length=128, description="New password")

    @model_validator(mode="after")
    def _require_token(self) -> ResetPasswordRequest:
        if not self.token and not self.reset_token:
            raise ValueError("A reset token is required.")
        return self


class ForgotPasswordResponse(_Base):
    message: str
    reset_token: str | None = Field(
        default=None,
        description="Development-only reset token. Absent in production.",
    )
    token: str | None = Field(
        default=None,
        description="Development-only reset token (alias of reset_token).",
    )
    expires_in: int | None = Field(
        default=None, description="Reset-token lifetime in seconds"
    )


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


class OrganizationCreateRequest(_Base):
    name: str = Field(min_length=2, max_length=160)
    slug: str | None = Field(default=None, min_length=2, max_length=80)


class OrganizationUpdateRequest(_Base):
    name: str | None = Field(default=None, min_length=2, max_length=160)


class WorkspaceCreateRequest(_Base):
    organization_id: UUID | None = None
    name: str = Field(min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)


class WorkspaceUpdateRequest(_Base):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=500)


class InvitationCreateRequest(_Base):
    organization_id: UUID | None = None
    workspace_id: UUID | None = None
    email: EmailStr
    role: Role = Role.MEMBER
    expires_in_days: int = Field(default=7, ge=1, le=30)


class InvitationRead(_Base):
    id: UUID
    organization_id: UUID
    workspace_id: UUID | None = None
    email: EmailStr
    role: Role
    status: str
    expires_at: datetime
    created_at: datetime
    token: str | None = Field(default=None, description="Development-only invitation token")


class InvitationAcceptRequest(_Base):
    token: str = Field(min_length=20, max_length=4096)
    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    password: str | None = Field(default=None, min_length=12, max_length=128)


class OrganizationMemberRoleUpdateRequest(_Base):
    role: Role


class WorkspaceMemberRoleUpdateRequest(_Base):
    role: Role
