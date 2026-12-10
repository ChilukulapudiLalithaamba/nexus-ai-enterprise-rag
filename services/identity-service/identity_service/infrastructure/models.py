"""Identity service models: organizations, users, workspaces, memberships.

Table ownership: the identity service owns every table in this module. Other
services reference these tables by foreign key (``users.id``,
``workspaces.id``) and never write to them.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

import sqlalchemy as sa
from nexus_common.db.base import Base, SoftDeleteMixin, TimestampMixin, UUIDPrimaryKeyMixin
from nexus_common.db.types import UTCDateTime
from nexus_common.enums import InvitationStatus, Role
from sqlalchemy.orm import Mapped, mapped_column


def _role_type() -> sa.Enum:
    return sa.Enum(
        Role,
        name="role",
        native_enum=False,
        length=32,
        validate_strings=True,
        values_callable=lambda enum_cls: [member.value for member in enum_cls],
    )


class Organization(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(sa.String(160), nullable=False)
    slug: Mapped[str] = mapped_column(sa.String(80), nullable=False, unique=True, index=True)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    plan: Mapped[str] = mapped_column(sa.String(32), nullable=False, default="community")


class User(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(sa.String(320), nullable=False, unique=True, index=True)
    full_name: Mapped[str] = mapped_column(sa.String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)
    is_verified: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    is_superuser: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=False)
    last_login_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    password_changed_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    failed_login_attempts: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)

    @property
    def display_name(self) -> str:
        return self.full_name or self.email


class Workspace(UUIDPrimaryKeyMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "workspaces"
    __table_args__ = (
        sa.UniqueConstraint("organization_id", "slug", name="uq_workspaces_org_slug"),
        sa.Index("ix_workspaces_organization_id", "organization_id"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(sa.String(160), nullable=False)
    slug: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(sa.String(500), nullable=True)


class Membership(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "memberships"
    __table_args__ = (
        sa.UniqueConstraint(
            "user_id", "organization_id", "workspace_id", name="uq_memberships_user_scope"
        ),
        sa.Index("ix_memberships_user_id", "user_id"),
        sa.Index("ix_memberships_organization_id", "organization_id"),
        sa.Index("ix_memberships_workspace_id", "workspace_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
    )
    role: Mapped[Role] = mapped_column(_role_type(), nullable=False, default=Role.MEMBER)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, default=True)


class RefreshToken(UUIDPrimaryKeyMixin, Base):
    """A refresh token record.

    Only a SHA-256 hash of the token is stored, so a database leak does not hand
    out usable sessions. Rotation is enforced through ``replaced_by_jti``.
    """

    __tablename__ = "refresh_tokens"
    __table_args__ = (
        sa.Index("ix_refresh_tokens_user_id", "user_id"),
        sa.Index("ix_refresh_tokens_jti", "jti", unique=True),
    )

    user_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True), nullable=True
    )
    jti: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    token_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    replaced_by_jti: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)

    @property
    def is_revoked(self) -> bool:
        return self.revoked_at is not None


class RoleRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Reference catalog of platform roles.

    The runtime authorization logic uses the in-code :class:`Role` enum, but
    this table keeps a canonical, queryable copy of the roles and their
    metadata so that reporting, seeding and future DB-driven permission
    overrides have a stable home. The ``name`` column matches a ``Role``
    enum value exactly.
    """

    __tablename__ = "roles"

    name: Mapped[str] = mapped_column(sa.String(32), nullable=False, unique=True, index=True)
    label: Mapped[str] = mapped_column(sa.String(80), nullable=False)
    rank: Mapped[int] = mapped_column(sa.Integer, nullable=False, default=0)
    description: Mapped[str | None] = mapped_column(sa.String(500), nullable=True)


class PermissionRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Reference catalog of platform permissions.

    Mirrors the :class:`Permission` enum: ``name`` matches a permission value
    exactly (e.g. ``org:read``). Stored so the role-permission matrix can be
    inspected and audited from the database.
    """

    __tablename__ = "permissions"

    name: Mapped[str] = mapped_column(sa.String(64), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(sa.String(500), nullable=True)


class RolePermission(UUIDPrimaryKeyMixin, Base):
    """Many-to-many link between :class:`RoleRecord` and :class:`PermissionRecord`.

    Composite primary key on (role_id, permission_id) prevents duplicate
    grants. Rows are seeded by the initial migration and kept in sync with the
    in-code role-permission matrix.
    """

    __tablename__ = "role_permissions"
    __table_args__ = (
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_pair"),
        sa.Index("ix_role_permissions_role_id", "role_id"),
        sa.Index("ix_role_permissions_permission_id", "permission_id"),
    )

    role_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
    )
    permission_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("permissions.id", ondelete="CASCADE"),
        nullable=False,
    )


class PasswordResetToken(UUIDPrimaryKeyMixin, Base):
    """A single-use password-reset token.

    Only a SHA-256 hash of the token is stored, mirroring the refresh-token
    pattern. Expiry and single use are enforced by ``expires_at`` and
    ``used_at``.
    """

    __tablename__ = "password_reset_tokens"
    __table_args__ = (
        sa.Index("ix_password_reset_tokens_user_id", "user_id"),
        sa.Index("ix_password_reset_tokens_token_hash", "token_hash", unique=True),
    )

    user_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)

    @property
    def is_used(self) -> bool:
        return self.used_at is not None


class Invitation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A pending invitation to join an organization or workspace.

    Invitations are created by administrators and redeemed (or revoked) later.
    Only a hash of any redemption token is stored, mirroring the refresh-token
    pattern. Expiry is enforced by ``expires_at``.
    """

    __tablename__ = "invitations"
    __table_args__ = (
        sa.Index("ix_invitations_organization_id", "organization_id"),
        sa.Index("ix_invitations_email", "email"),
        sa.Index("ix_invitations_status", "status"),
    )

    organization_id: Mapped[UUID] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
    )
    workspace_id: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
        nullable=True,
    )
    email: Mapped[str] = mapped_column(sa.String(320), nullable=False)
    role: Mapped[Role] = mapped_column(_role_type(), nullable=False, default=Role.MEMBER)
    invited_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    token_hash: Mapped[str | None] = mapped_column(sa.String(64), nullable=True)
    status: Mapped[InvitationStatus] = mapped_column(
        sa.Enum(
            InvitationStatus,
            name="invitation_status",
            native_enum=False,
            length=16,
            validate_strings=True,
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        nullable=False,
        default=InvitationStatus.PENDING,
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    accepted_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    accepted_by: Mapped[UUID | None] = mapped_column(
        sa.Uuid(as_uuid=True),
        sa.ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )


IDENTITY_TABLES: tuple[str, ...] = (
    Organization.__tablename__,
    User.__tablename__,
    Workspace.__tablename__,
    Membership.__tablename__,
    PasswordResetToken.__tablename__,
    RefreshToken.__tablename__,
    RoleRecord.__tablename__,
    PermissionRecord.__tablename__,
    RolePermission.__tablename__,
    Invitation.__tablename__,
)

__all__ = [
    "IDENTITY_TABLES",
    "Invitation",
    "Membership",
    "Organization",
    "PasswordResetToken",
    "PermissionRecord",
    "RefreshToken",
    "RolePermission",
    "RoleRecord",
    "User",
    "Workspace",
]
