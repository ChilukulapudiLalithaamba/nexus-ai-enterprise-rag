"""Repository layer for identity persistence (no business rules here)."""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from nexus_common.enums import InvitationStatus, Role
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from identity_service.infrastructure.models import (
    Invitation,
    Membership,
    Organization,
    PasswordResetToken,
    RefreshToken,
    User,
    Workspace,
)


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, user_id: UUID) -> User | None:
        stmt = select(User).where(User.id == user_id, User.deleted_at.is_(None))
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email, User.deleted_at.is_(None))
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def email_exists(self, email: str) -> bool:
        return await self.get_by_email(email) is not None

    async def add(self, user: User) -> User:
        self.session.add(user)
        await self.session.flush()
        return user


class OrganizationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, organization_id: UUID) -> Organization | None:
        stmt = select(Organization).where(
            Organization.id == organization_id, Organization.deleted_at.is_(None)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def slug_exists(self, slug: str) -> bool:
        stmt = select(Organization.id).where(Organization.slug == slug)
        return (await self.session.execute(stmt)).first() is not None

    async def add(self, organization: Organization) -> Organization:
        self.session.add(organization)
        await self.session.flush()
        return organization


class WorkspaceRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, workspace_id: UUID) -> Workspace | None:
        stmt = select(Workspace).where(
            Workspace.id == workspace_id, Workspace.deleted_at.is_(None)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_for_organization(self, organization_id: UUID) -> list[Workspace]:
        stmt = (
            select(Workspace)
            .where(
                Workspace.organization_id == organization_id,
                Workspace.deleted_at.is_(None),
            )
            .order_by(Workspace.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def default_for_organization(self, organization_id: UUID) -> Workspace | None:
        stmt = (
            select(Workspace)
            .where(
                Workspace.organization_id == organization_id,
                Workspace.deleted_at.is_(None),
            )
            .order_by(Workspace.created_at.asc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def slug_exists(self, organization_id: UUID, slug: str) -> bool:
        stmt = select(Workspace.id).where(
            Workspace.organization_id == organization_id, Workspace.slug == slug
        )
        return (await self.session.execute(stmt)).first() is not None

    async def add(self, workspace: Workspace) -> Workspace:
        self.session.add(workspace)
        await self.session.flush()
        return workspace


class MembershipRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_for_user_and_workspace(
        self, user_id: UUID, workspace_id: UUID
    ) -> Membership | None:
        stmt = select(Membership).where(
            Membership.user_id == user_id,
            Membership.workspace_id == workspace_id,
            Membership.is_active.is_(True),
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def get_for_user_and_organization(
        self, user_id: UUID, organization_id: UUID
    ) -> Membership | None:
        stmt = (
            select(Membership)
            .where(
                Membership.user_id == user_id,
                Membership.organization_id == organization_id,
                Membership.is_active.is_(True),
            )
            .order_by(Membership.created_at.asc())
        )
        return (await self.session.execute(stmt)).scalars().first()

    async def first_for_user(self, user_id: UUID) -> Membership | None:
        stmt = (
            select(Membership)
            .where(Membership.user_id == user_id, Membership.is_active.is_(True))
            .order_by(Membership.created_at.asc())
            .limit(1)
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_for_organization(self, organization_id: UUID) -> list[Membership]:
        stmt = (
            select(Membership)
            .where(
                Membership.organization_id == organization_id,
                Membership.is_active.is_(True),
            )
            .order_by(Membership.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def list_for_user(self, user_id: UUID) -> list[Membership]:
        stmt = (
            select(Membership)
            .where(Membership.user_id == user_id, Membership.is_active.is_(True))
            .order_by(Membership.created_at.asc())
        )
        return list((await self.session.execute(stmt)).scalars().all())

    async def add(self, membership: Membership) -> Membership:
        self.session.add(membership)
        await self.session.flush()
        return membership


class RefreshTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, token: RefreshToken) -> RefreshToken:
        self.session.add(token)
        await self.session.flush()
        return token

    async def get_by_jti(self, jti: str) -> RefreshToken | None:
        stmt = select(RefreshToken).where(RefreshToken.jti == jti)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def revoke(self, token: RefreshToken, *, at: datetime, replaced_by_jti: str | None = None) -> None:
        token.revoked_at = at
        token.replaced_by_jti = replaced_by_jti
        await self.session.flush()

    async def revoke_all_for_user(self, user_id: UUID, *, at: datetime) -> int:
        stmt = select(RefreshToken).where(
            RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None)
        )
        tokens = list((await self.session.execute(stmt)).scalars().all())
        for token in tokens:
            token.revoked_at = at
        await self.session.flush()
        return len(tokens)


class InvitationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, invitation: Invitation) -> Invitation:
        self.session.add(invitation)
        await self.session.flush()
        return invitation

    async def get_by_id(self, invitation_id: UUID) -> Invitation | None:
        stmt = select(Invitation).where(Invitation.id == invitation_id)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def get_by_token_hash(self, token_hash: str) -> Invitation | None:
        stmt = select(Invitation).where(Invitation.token_hash == token_hash)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def list_for_organization(
        self, organization_id: UUID, *, status: str | None = None
    ) -> list[Invitation]:
        stmt = select(Invitation).where(Invitation.organization_id == organization_id)
        if status is not None:
            stmt = stmt.where(Invitation.status == status)
        stmt = stmt.order_by(Invitation.created_at.desc())
        return list((await self.session.execute(stmt)).scalars().all())

    async def get_pending_for_email(
        self, organization_id: UUID, email: str
    ) -> Invitation | None:
        stmt = select(Invitation).where(
            Invitation.organization_id == organization_id,
            Invitation.email == email,
            Invitation.status == InvitationStatus.PENDING,
        )
        return (await self.session.execute(stmt)).scalar_one_or_none()


class PasswordResetTokenRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def add(self, token: PasswordResetToken) -> PasswordResetToken:
        self.session.add(token)
        await self.session.flush()
        return token

    async def get_by_hash(self, token_hash: str) -> PasswordResetToken | None:
        stmt = select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
        return (await self.session.execute(stmt)).scalar_one_or_none()

    async def mark_used(self, token: PasswordResetToken, *, at: datetime) -> None:
        token.used_at = at
        await self.session.flush()

    async def revoke_unused_for_user(self, user_id: UUID, *, at: datetime) -> int:
        stmt = select(PasswordResetToken).where(
            PasswordResetToken.user_id == user_id,
            PasswordResetToken.used_at.is_(None),
        )
        tokens = list((await self.session.execute(stmt)).scalars().all())
        for token in tokens:
            token.used_at = at
        await self.session.flush()
        return len(tokens)


def coerce_role(role: Role | str) -> Role:
    return role if isinstance(role, Role) else Role(role)


__all__ = [
    "InvitationRepository",
    "MembershipRepository",
    "OrganizationRepository",
    "PasswordResetTokenRepository",
    "RefreshTokenRepository",
    "UserRepository",
    "WorkspaceRepository",
    "coerce_role",
]
