"""Identity application service.

Contains the authentication use-cases: registration, login, refresh-token
rotation, logout, profile, password change and membership management. HTTP and
database details stay outside this module.
"""

from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from uuid import UUID

from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.db.session import Database
from nexus_common.enums import InvitationStatus, Permission, Role
from nexus_common.exceptions import (
    AuthenticationError,
    ConflictError,
    NotFoundError,
    PermissionDeniedError,
    ValidationError,
)
from nexus_common.text import normalize_email, slugify
from nexus_common.time import utcnow
from nexus_contracts.auth import (
    InvitationRead,
    LoginRequest,
    MemberRead,
    MembershipRead,
    MeResponse,
    OrganizationRead,
    RegisterRequest,
    TokenPair,
    UserRead,
    WorkspaceRead,
)
from nexus_observability.logging import get_logger
from nexus_security.jwt import IssuedToken, JwtService
from nexus_security.passwords import (
    hash_password,
    password_needs_rehash,
    validate_password_strength,
    verify_password,
)
from nexus_security.permissions import permissions_for
from nexus_security.tenant import TenantContext
from sqlalchemy import select

from identity_service.infrastructure.models import (
    Invitation,
    Membership,
    Organization,
    PasswordResetToken,
    RefreshToken,
    User,
    Workspace,
)
from identity_service.infrastructure.repositories import (
    InvitationRepository,
    MembershipRepository,
    OrganizationRepository,
    PasswordResetTokenRepository,
    RefreshTokenRepository,
    UserRepository,
    WorkspaceRepository,
)

logger = get_logger(__name__)


@dataclass(frozen=True)
class AuthenticatedSession:
    """Everything produced by a successful authentication."""

    user: User
    organization: Organization
    workspace: Workspace | None
    membership: Membership
    tokens: TokenPair


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    """A real hash used to equalise timing when the email is unknown."""
    return hash_password("timing-equalisation-placeholder-value")


class IdentityService:
    def __init__(
        self,
        database: Database,
        jwt_service: JwtService,
        *,
        audit: AuditWriter | None = None,
        max_failed_logins: int = 5,
        lockout_minutes: int = 15,
        default_plan: str = "community",
        environment: str = "production",
    ) -> None:
        self._database = database
        self._jwt = jwt_service
        self._audit: AuditWriter = audit or NullAuditWriter()
        self._max_failed_logins = max_failed_logins
        self._lockout_minutes = lockout_minutes
        self._default_plan = default_plan
        self._environment = environment

    # ------------------------------------------------------------- helpers
    async def _assert_org_access(self, tenant: TenantContext, organization_id: UUID) -> None:
        async with self._database.read_only() as session:
            membership = await MembershipRepository(session).get_for_user_and_organization(
                tenant.user_id, organization_id
            )
        if membership is None:
            raise PermissionDeniedError("This organization is outside your access scope.")

    async def _assert_workspace_access(self, tenant: TenantContext, workspace_id: UUID) -> None:
        async with self._database.read_only() as session:
            ws = await WorkspaceRepository(session).get_by_id(workspace_id)
            if ws is None:
                raise NotFoundError("Workspace not found.")
            membership = await MembershipRepository(session).get_for_user_and_organization(
                tenant.user_id, ws.organization_id
            )
        if membership is None:
            raise PermissionDeniedError("This workspace is outside your access scope.")

    async def _unique_org_slug(self, session, name: str) -> str:
        repository = OrganizationRepository(session)
        base = slugify(name, fallback="organization")
        candidate = base
        for index in range(2, 50):
            if not await repository.slug_exists(candidate):
                return candidate
            candidate = f"{base}-{index}"
        raise ConflictError("Could not allocate a unique organization slug.")

    async def _unique_workspace_slug(self, session, organization_id: UUID, name: str) -> str:
        repository = WorkspaceRepository(session)
        base = slugify(name, fallback="workspace")
        candidate = base
        for index in range(2, 50):
            if not await repository.slug_exists(organization_id, candidate):
                return candidate
            candidate = f"{base}-{index}"
        raise ConflictError("Could not allocate a unique workspace slug.")

    async def _issue_tokens(
        self,
        session,
        *,
        user: User,
        organization_id: UUID,
        workspace_id: UUID | None,
        role: Role,
        user_agent: str | None,
        ip_address: str | None,
    ) -> TokenPair:
        access: IssuedToken = self._jwt.create_access_token(
            subject=user.id,
            organization_id=organization_id,
            workspace_id=workspace_id,
            role=role.value,
            scopes=tuple(permission.value for permission in permissions_for(role)),
        )
        refresh: IssuedToken = self._jwt.create_refresh_token(
            subject=user.id,
            organization_id=organization_id,
            workspace_id=workspace_id,
            role=role.value,
        )
        repository = RefreshTokenRepository(session)
        await repository.add(
            RefreshToken(
                user_id=user.id,
                organization_id=organization_id,
                workspace_id=workspace_id,
                jti=refresh.payload.jti,
                token_hash=_token_hash(refresh.token),
                issued_at=utcnow(),
                expires_at=self._jwt.expires_at_datetime(refresh.payload),
                user_agent=(user_agent or "")[:255] or None,
                ip_address=(ip_address or "")[:64] or None,
            )
        )
        return TokenPair(
            access_token=access.token,
            refresh_token=refresh.token,
            expires_in=access.expires_in,
        )

    # ---------------------------------------------------------- use cases
    async def register(
        self,
        payload: RegisterRequest,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> AuthenticatedSession:
        email = normalize_email(payload.email)
        validate_password_strength(payload.password, email=email)

        async with self._database.transaction() as session:
            users = UserRepository(session)
            if await users.email_exists(email):
                raise ConflictError(
                    "An account with this email already exists.", code="email_taken"
                )

            organizations = OrganizationRepository(session)
            organization_name = payload.organization_name or f"{payload.full_name} Organization"
            organization = await organizations.add(
                Organization(
                    name=organization_name,
                    slug=await self._unique_org_slug(session, organization_name),
                    plan=self._default_plan,
                )
            )

            workspaces = WorkspaceRepository(session)
            workspace_name = payload.workspace_name or "General"
            workspace = await workspaces.add(
                Workspace(
                    organization_id=organization.id,
                    name=workspace_name,
                    slug=await self._unique_workspace_slug(
                        session, organization.id, workspace_name
                    ),
                    description="Default workspace",
                )
            )

            user = await users.add(
                User(
                    email=email,
                    full_name=payload.full_name.strip(),
                    password_hash=hash_password(payload.password),
                    is_active=True,
                    is_verified=False,  # no email delivery in v1 — see docs
                    password_changed_at=utcnow(),
                )
            )

            membership = await MembershipRepository(session).add(
                Membership(
                    user_id=user.id,
                    organization_id=organization.id,
                    workspace_id=workspace.id,
                    role=Role.ORG_ADMIN,
                )
            )

            tokens = await self._issue_tokens(
                session,
                user=user,
                organization_id=organization.id,
                workspace_id=workspace.id,
                role=Role.ORG_ADMIN,
                user_agent=user_agent,
                ip_address=ip_address,
            )

            await self._audit.write(
                action="auth.register",
                resource_type="user",
                resource_id=str(user.id),
                organization_id=organization.id,
                workspace_id=workspace.id,
                actor_id=user.id,
                actor_email=user.email,
                ip_address=ip_address,
                detail={"organization": organization.name},
            )
            logger.info(
                "user registered",
                extra={"user_id": str(user.id), "organization_id": str(organization.id)},
            )
            return AuthenticatedSession(
                user=user,
                organization=organization,
                workspace=workspace,
                membership=membership,
                tokens=tokens,
            )

    async def login(
        self,
        payload: LoginRequest,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> AuthenticatedSession:
        email = normalize_email(payload.email)
        async with self._database.transaction() as session:
            users = UserRepository(session)
            user = await users.get_by_email(email)
            if user is None:
                # Verify against a dummy hash so a missing account and a wrong
                # password take comparable time.
                verify_password(payload.password, _dummy_hash())
                raise AuthenticationError(
                    "Email or password is incorrect.", code="invalid_credentials"
                )

            now = utcnow()
            if user.locked_until and user.locked_until > now:
                raise AuthenticationError(
                    "The account is temporarily locked. Try again later.",
                    code="account_locked",
                )

            if not verify_password(payload.password, user.password_hash):
                user.failed_login_attempts += 1
                if user.failed_login_attempts >= self._max_failed_logins:
                    user.locked_until = now + timedelta(minutes=self._lockout_minutes)
                    user.failed_login_attempts = 0
                membership_for_audit = await MembershipRepository(
                    session
                ).first_for_user(user.id)
                if membership_for_audit is not None:
                    await self._audit.write(
                        action="auth.login_failed",
                        resource_type="user",
                        resource_id=str(user.id),
                        organization_id=membership_for_audit.organization_id,
                        actor_id=user.id,
                        actor_email=user.email,
                        outcome="failure",
                        ip_address=ip_address,
                        detail={"reason": "invalid_password"},
                    )
                # Persist the counter and the audit row before raising: the
                # caller sees an error, but the lockout state must survive.
                await session.commit()
                raise AuthenticationError(
                    "Email or password is incorrect.", code="invalid_credentials"
                )

            if not user.is_active:
                raise AuthenticationError("This account is disabled.", code="account_inactive")

            if password_needs_rehash(user.password_hash):
                user.password_hash = hash_password(payload.password)

            user.failed_login_attempts = 0
            user.locked_until = None
            user.last_login_at = now

            membership = await MembershipRepository(session).first_for_user(user.id)
            if membership is None:
                raise PermissionDeniedError(
                    "This account is not a member of any organization.",
                    code="no_membership",
                )

            organization = await OrganizationRepository(session).get_by_id(
                membership.organization_id
            )
            if organization is None:
                raise PermissionDeniedError(
                    "The organization for this account is not available.",
                    code="no_membership",
                )

            workspace = (
                await WorkspaceRepository(session).get_by_id(membership.workspace_id)
                if membership.workspace_id
                else await WorkspaceRepository(session).default_for_organization(
                    membership.organization_id
                )
            )

            tokens = await self._issue_tokens(
                session,
                user=user,
                organization_id=membership.organization_id,
                workspace_id=workspace.id if workspace else None,
                role=membership.role,
                user_agent=user_agent,
                ip_address=ip_address,
            )
            await self._audit.write(
                action="auth.login",
                resource_type="user",
                resource_id=str(user.id),
                organization_id=membership.organization_id,
                workspace_id=workspace.id if workspace else None,
                actor_id=user.id,
                actor_email=user.email,
                ip_address=ip_address,
            )
            return AuthenticatedSession(
                user=user,
                organization=organization,
                workspace=workspace,
                membership=membership,
                tokens=tokens,
            )

    async def refresh(
        self,
        refresh_token: str,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> TokenPair:
        payload = self._jwt.decode_refresh_token(refresh_token)
        presented_hash = _token_hash(refresh_token)

        async with self._database.transaction() as session:
            repository = RefreshTokenRepository(session)
            record = await repository.get_by_jti(payload.jti)
            if record is None or record.token_hash != presented_hash:
                raise AuthenticationError(
                    "The refresh token is not recognised.", code="refresh_token_invalid"
                )

            if record.revoked_at is not None:
                # Token reuse: revoke every session for that user. The revocation
                # must be committed before raising, because the request fails.
                await repository.revoke_all_for_user(record.user_id, at=utcnow())
                await session.commit()
                logger.warning(
                    "refresh token reuse detected",
                    extra={"user_id": str(record.user_id), "jti": record.jti},
                )
                raise AuthenticationError(
                    "The refresh token was already used. All sessions were revoked.",
                    code="refresh_token_reused",
                )

            if record.expires_at <= utcnow():
                await repository.revoke(record, at=utcnow())
                raise AuthenticationError(
                    "The refresh token has expired.", code="refresh_token_expired"
                )

            users = UserRepository(session)
            user = await users.get_by_id(record.user_id)
            if user is None or not user.is_active:
                raise AuthenticationError("This account is no longer active.", code="account_inactive")

            memberships = MembershipRepository(session)
            membership = (
                await memberships.get_for_user_and_workspace(user.id, record.workspace_id)
                if record.workspace_id
                else None
            ) or await memberships.get_for_user_and_organization(user.id, record.organization_id)
            if membership is None:
                raise AuthenticationError(
                    "The membership for this session no longer exists.",
                    code="no_membership",
                )

            workspace_id = record.workspace_id or membership.workspace_id
            tokens = await self._issue_tokens(
                session,
                user=user,
                organization_id=membership.organization_id,
                workspace_id=workspace_id,
                role=membership.role,
                user_agent=user_agent,
                ip_address=ip_address,
            )
            new_jti = self._jwt.decode_refresh_token(tokens.refresh_token).jti
            await repository.revoke(record, at=utcnow(), replaced_by_jti=new_jti)
            await self._audit.write(
                action="auth.refresh",
                resource_type="session",
                resource_id=record.jti,
                organization_id=membership.organization_id,
                workspace_id=workspace_id,
                actor_id=user.id,
                actor_email=user.email,
                ip_address=ip_address,
            )
            return tokens

    async def logout(self, *, refresh_token: str | None, tenant: TenantContext | None) -> int:
        """Revoke the presented refresh token, or every token for the caller."""
        revoked = 0
        async with self._database.transaction() as session:
            repository = RefreshTokenRepository(session)
            if refresh_token:
                try:
                    payload = self._jwt.decode_refresh_token(refresh_token)
                except AuthenticationError:
                    return 0
                record = await repository.get_by_jti(payload.jti)
                if record is not None and record.revoked_at is None:
                    await repository.revoke(record, at=utcnow())
                    revoked = 1
            elif tenant is not None:
                revoked = await repository.revoke_all_for_user(tenant.user_id, at=utcnow())

            if tenant is not None:
                await self._audit.write(
                    action="auth.logout",
                    resource_type="session",
                    organization_id=tenant.organization_id,
                    workspace_id=tenant.workspace_id,
                    actor_id=tenant.user_id,
                    actor_email=tenant.email,
                    detail={"revoked": revoked},
                )
        return revoked

    async def resolve_tenant(
        self,
        access_token: str,
        *,
        requested_workspace_id: UUID | None = None,
    ) -> TenantContext:
        """Validate a token against live database state and build the tenant context."""
        payload = self._jwt.decode_access_token(access_token)
        async with self._database.read_only() as session:
            user = await UserRepository(session).get_by_id(payload.subject)
            if user is None or not user.is_active:
                raise AuthenticationError(
                    "The session is no longer valid.", code="session_invalid"
                )

            memberships = MembershipRepository(session)
            organization_id = payload.organization_id
            membership: Membership | None = None
            if organization_id is not None:
                membership = await memberships.get_for_user_and_organization(
                    user.id, organization_id
                )
            if membership is None:
                membership = await memberships.first_for_user(user.id)
            if membership is None:
                raise AuthenticationError(
                    "The session is no longer attached to an organization.",
                    code="no_membership",
                )

            workspace_id = requested_workspace_id or payload.workspace_id or membership.workspace_id
            if workspace_id is not None:
                workspace = await WorkspaceRepository(session).get_by_id(workspace_id)
                if workspace is None or workspace.organization_id != membership.organization_id:
                    raise PermissionDeniedError("This workspace is outside your organization.")
                if (
                    membership.workspace_id is not None
                    and membership.workspace_id != workspace_id
                ):
                    raise PermissionDeniedError("This workspace is outside your access scope.")

            return TenantContext(
                user_id=user.id,
                email=user.email,
                organization_id=membership.organization_id,
                workspace_id=workspace_id,
                role=membership.role,
            )

    async def me(self, tenant: TenantContext) -> MeResponse:
        async with self._database.read_only() as session:
            user = await UserRepository(session).get_by_id(tenant.user_id)
            if user is None:
                raise AuthenticationError("The account no longer exists.")
            organization = await OrganizationRepository(session).get_by_id(
                tenant.organization_id
            )
            if organization is None:
                raise NotFoundError("Organization not found.")
            workspace = (
                await WorkspaceRepository(session).get_by_id(tenant.workspace_id)
                if tenant.workspace_id
                else None
            )
            membership = (
                await MembershipRepository(session).get_for_user_and_workspace(
                    tenant.user_id, tenant.workspace_id
                )
                if tenant.workspace_id
                else None
            ) or await MembershipRepository(session).get_for_user_and_organization(
                tenant.user_id, tenant.organization_id
            )
            if membership is None:
                raise NotFoundError("Membership not found.")

            return MeResponse(
                user=self._to_user_read(user),
                organization=self._to_org_read(organization),
                workspace=self._to_workspace_read(workspace) if workspace else None,
                membership=self._to_membership_read(membership),
                permissions=sorted(
                    permission.value for permission in permissions_for(tenant.role)
                ),
            )

    async def change_password(
        self, tenant: TenantContext, *, current_password: str, new_password: str
    ) -> None:
        if current_password == new_password:
            raise ValidationError("The new password must differ from the current password.")
        validate_password_strength(new_password, email=tenant.email)
        async with self._database.transaction() as session:
            users = UserRepository(session)
            user = await users.get_by_id(tenant.user_id)
            if user is None:
                raise NotFoundError("Account not found.")
            if not verify_password(current_password, user.password_hash):
                raise AuthenticationError(
                    "The current password is incorrect.", code="invalid_credentials"
                )
            user.password_hash = hash_password(new_password)
            user.password_changed_at = utcnow()
            await RefreshTokenRepository(session).revoke_all_for_user(user.id, at=utcnow())
            await self._audit.write(
                action="auth.password_changed",
                resource_type="user",
                resource_id=str(user.id),
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                actor_id=user.id,
                actor_email=user.email,
            )

    async def logout_all(self, tenant: TenantContext) -> int:
        """Revoke every refresh token belonging to the caller."""
        revoked = 0
        async with self._database.transaction() as session:
            repository = RefreshTokenRepository(session)
            revoked = await repository.revoke_all_for_user(tenant.user_id, at=utcnow())
            await self._audit.write(
                action="auth.logout_all",
                resource_type="session",
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"revoked": revoked},
            )
        return revoked

    async def forgot_password(
        self,
        email: str,
        *,
        ip_address: str | None = None,
        user_agent: str | None = None,
    ) -> str | None:
        """Start a password reset flow.

        Returns the raw reset token only in development/test environments; in
        production the token is delivered out of band and this returns ``None``.
        The response is identical whether or not the email is registered.
        """
        normalized = normalize_email(email)
        issued_token: str | None = None
        async with self._database.transaction() as session:
            users = UserRepository(session)
            user = await users.get_by_email(normalized)
            if user is not None and user.is_active:
                repository = PasswordResetTokenRepository(session)
                await repository.revoke_unused_for_user(user.id, at=utcnow())
                raw_token = secrets.token_urlsafe(32)
                await repository.add(
                    PasswordResetToken(
                        user_id=user.id,
                        token_hash=_token_hash(raw_token),
                        issued_at=utcnow(),
                        expires_at=utcnow() + timedelta(minutes=30),
                        ip_address=(ip_address or "")[:64] or None,
                        user_agent=(user_agent or "")[:255] or None,
                    )
                )
                membership_for_audit = await MembershipRepository(
                    session
                ).first_for_user(user.id)
                if membership_for_audit is not None:
                    await self._audit.write(
                        action="auth.password_reset_requested",
                        resource_type="user",
                        resource_id=str(user.id),
                        organization_id=membership_for_audit.organization_id,
                        actor_id=user.id,
                        actor_email=user.email,
                        ip_address=ip_address,
                    )
                if self._environment in {"development", "test"}:
                    issued_token = raw_token
            else:
                # Keep timing roughly comparable for unknown accounts.
                verify_password("timing-equalisation-placeholder-value", _dummy_hash())

        return issued_token

    async def reset_password(self, token: str, new_password: str) -> None:
        if not token:
            raise AuthenticationError(
                "The password reset token is invalid or expired.",
                code="reset_token_invalid",
            )
        presented_hash = _token_hash(token)
        async with self._database.transaction() as session:
            repository = PasswordResetTokenRepository(session)
            record = await repository.get_by_hash(presented_hash)
            now = utcnow()
            if (
                record is None
                or record.used_at is not None
                or record.expires_at <= now
            ):
                raise AuthenticationError(
                    "The password reset token is invalid or expired.",
                    code="reset_token_invalid",
                )

            users = UserRepository(session)
            user = await users.get_by_id(record.user_id)
            if user is None or not user.is_active:
                raise AuthenticationError(
                    "The password reset token is invalid or expired.",
                    code="reset_token_invalid",
                )

            validate_password_strength(new_password, email=user.email)
            user.password_hash = hash_password(new_password)
            user.password_changed_at = now
            user.failed_login_attempts = 0
            user.locked_until = None
            user.is_verified = True
            await repository.mark_used(record, at=now)
            await repository.revoke_unused_for_user(user.id, at=now)
            await RefreshTokenRepository(session).revoke_all_for_user(user.id, at=now)
            membership_for_audit = await MembershipRepository(
                session
            ).first_for_user(user.id)
            if membership_for_audit is not None:
                await self._audit.write(
                    action="auth.password_reset",
                    resource_type="user",
                    resource_id=str(user.id),
                    organization_id=membership_for_audit.organization_id,
                    actor_id=user.id,
                    actor_email=user.email,
                )

    async def list_members(self, tenant: TenantContext) -> list[MemberRead]:
        if not tenant.allows(Permission.ORG_READ):
            raise PermissionDeniedError("You cannot view the members of this organization.")
        async with self._database.read_only() as session:
            memberships = await MembershipRepository(session).list_for_organization(
                tenant.organization_id
            )
            users = UserRepository(session)
            members: list[MemberRead] = []
            for membership in memberships:
                user = await users.get_by_id(membership.user_id)
                if user is None:
                    continue
                members.append(
                    MemberRead(
                        user=self._to_user_read(user),
                        membership=self._to_membership_read(membership),
                    )
                )
            return members

    async def invite_member(
        self,
        tenant: TenantContext,
        *,
        email: str,
        full_name: str,
        role: Role,
        workspace_id: UUID | None,
        password: str | None,
    ) -> MemberRead:
        if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
            raise PermissionDeniedError("You cannot add members to this organization.")
        if role is Role.SUPER_ADMIN and tenant.role is not Role.SUPER_ADMIN:
            raise PermissionDeniedError("Only a super admin can grant the super admin role.")

        normalized = normalize_email(email)
        if password:
            validate_password_strength(password, email=normalized)

        async with self._database.transaction() as session:
            users = UserRepository(session)
            existing = await users.get_by_email(normalized)
            if existing is not None:
                raise ConflictError("A user with this email already exists.", code="email_taken")

            organizations = OrganizationRepository(session)
            organization = await organizations.get_by_id(tenant.organization_id)
            if organization is None:
                raise NotFoundError("Organization not found.")

            target_workspace_id = workspace_id or tenant.workspace_id
            if target_workspace_id is not None:
                workspace = await WorkspaceRepository(session).get_by_id(target_workspace_id)
                if workspace is None or workspace.organization_id != tenant.organization_id:
                    raise PermissionDeniedError("This workspace is outside your organization.")

            user = await users.add(
                User(
                    email=normalized,
                    full_name=full_name.strip(),
                    # An unusable hash: the account is inactive until an
                    # administrator sets a password (no email delivery in v1).
                    password_hash=hash_password(f"{normalized}-{utcnow().isoformat()}-pending"),
                    is_active=bool(password),
                    is_verified=False,
                    password_changed_at=utcnow() if password else None,
                )
            )
            if password:
                user.password_hash = hash_password(password)

            membership = await MembershipRepository(session).add(
                Membership(
                    user_id=user.id,
                    organization_id=organization.id,
                    workspace_id=target_workspace_id,
                    role=role,
                )
            )
            await self._audit.write(
                action="member.invited",
                resource_type="membership",
                resource_id=str(membership.id),
                organization_id=organization.id,
                workspace_id=target_workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"invited_email": normalized, "role": role.value},
            )
            return MemberRead(
                user=self._to_user_read(user),
                membership=self._to_membership_read(membership),
            )

    # ------------------------------------------------- organizations
    async def list_organizations(self, user_id: UUID) -> list[OrganizationRead]:
        async with self._database.read_only() as session:
            memberships = await MembershipRepository(session).list_for_user_orgs(user_id) if hasattr(MembershipRepository(session), "list_for_user_orgs") else None
        # fallback
        if memberships is None:
            async with self._database.read_only() as session:
                stmt_members = select(Membership).where(
                    Membership.user_id == user_id, Membership.is_active.is_(True)
                )
                memberships = list((await session.execute(stmt_members)).scalars().all())
                orgs: list[OrganizationRead] = []
                org_repo = OrganizationRepository(session)
                seen: set[UUID] = set()
                for m in memberships:
                    if m.organization_id in seen:
                        continue
                    seen.add(m.organization_id)
                    org = await org_repo.get_by_id(m.organization_id)
                    if org is not None and org.deleted_at is None:
                        orgs.append(self._to_org_read(org))
                return orgs
        return []

    async def create_organization(
        self,
        *,
        creator_user_id: UUID,
        name: str,
        ip_address: str | None = None,
    ) -> OrganizationRead:
        # Reuse register-like flow but for an existing user creating a new org.
        async with self._database.transaction() as session:
            users = UserRepository(session)
            user = await users.get_by_id(creator_user_id)
            if user is None or not user.is_active:
                raise AuthenticationError("Account not found or inactive.")
            organizations = OrganizationRepository(session)
            organization = await organizations.add(
                Organization(name=name.strip(), slug=await self._unique_org_slug(session, name), plan=self._default_plan)
            )
            workspaces = WorkspaceRepository(session)
            workspace = await workspaces.add(
                Workspace(
                    organization_id=organization.id,
                    name="General",
                    slug=await self._unique_workspace_slug(session, organization.id, "General"),
                    description="Default workspace",
                )
            )
            await MembershipRepository(session).add(
                Membership(user_id=user.id, organization_id=organization.id, workspace_id=workspace.id, role=Role.ORG_ADMIN)
            )
            await self._audit.write(
                action="organization.created",
                resource_type="organization",
                resource_id=str(organization.id),
                organization_id=organization.id,
                workspace_id=workspace.id,
                actor_id=user.id,
                actor_email=user.email,
                ip_address=ip_address,
            )
            return self._to_org_read(organization)

    async def get_organization(self, tenant: TenantContext, organization_id: UUID) -> OrganizationRead:
        await self._assert_org_access(tenant, organization_id)
        async with self._database.read_only() as session:
            org = await OrganizationRepository(session).get_by_id(organization_id)
            if org is None or org.deleted_at is not None:
                raise NotFoundError("Organization not found.")
            return self._to_org_read(org)

    async def update_organization(
        self, tenant: TenantContext, organization_id: UUID, *, name: str | None
    ) -> OrganizationRead:
        await self._assert_org_access(tenant, organization_id)
        if not tenant.allows(Permission.ORG_UPDATE):
            raise PermissionDeniedError("You cannot update this organization.")
        async with self._database.transaction() as session:
            org = await OrganizationRepository(session).get_by_id(organization_id)
            if org is None or org.deleted_at is not None:
                raise NotFoundError("Organization not found.")
            if name:
                org.name = name.strip()
            await self._audit.write(
                action="organization.updated",
                resource_type="organization",
                resource_id=str(org.id),
                organization_id=org.id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
            )
            return self._to_org_read(org)

    async def delete_organization(self, tenant: TenantContext, organization_id: UUID) -> None:
        await self._assert_org_access(tenant, organization_id)
        if not tenant.allows(Permission.ORG_UPDATE):
            raise PermissionDeniedError("You cannot delete this organization.")
        async with self._database.transaction() as session:
            org = await OrganizationRepository(session).get_by_id(organization_id)
            if org is None:
                raise NotFoundError("Organization not found.")
            org.deleted_at = utcnow()
            org.is_active = False
            await self._audit.write(
                action="organization.deleted",
                resource_type="organization",
                resource_id=str(org.id),
                organization_id=org.id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
            )

    # ---------------------------------------------------- workspaces
    async def list_workspaces(self, tenant: TenantContext, organization_id: UUID | None = None) -> list[WorkspaceRead]:
        org_id = organization_id or tenant.organization_id
        await self._assert_org_access(tenant, org_id)
        async with self._database.read_only() as session:
            workspaces = await WorkspaceRepository(session).list_for_organization(org_id)
            return [self._to_workspace_read(w) for w in workspaces]

    async def create_workspace(
        self,
        tenant: TenantContext,
        *,
        organization_id: UUID | None,
        name: str,
        description: str | None,
    ) -> WorkspaceRead:
        org_id = organization_id or tenant.organization_id
        await self._assert_org_access(tenant, org_id)
        if not tenant.allows(Permission.WORKSPACE_CREATE):
            raise PermissionDeniedError("You cannot create workspaces.")
        async with self._database.transaction() as session:
            org = await OrganizationRepository(session).get_by_id(org_id)
            if org is None or org.deleted_at is not None:
                raise NotFoundError("Organization not found.")
            workspaces = WorkspaceRepository(session)
            workspace = await workspaces.add(
                Workspace(
                    organization_id=org_id,
                    name=name.strip(),
                    slug=await self._unique_workspace_slug(session, org_id, name),
                    description=description,
                )
            )
            await self._audit.write(
                action="workspace.created",
                resource_type="workspace",
                resource_id=str(workspace.id),
                organization_id=org_id,
                workspace_id=workspace.id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
            )
            return self._to_workspace_read(workspace)

    async def get_workspace(self, tenant: TenantContext, workspace_id: UUID) -> WorkspaceRead:
        async with self._database.read_only() as session:
            ws = await WorkspaceRepository(session).get_by_id(workspace_id)
            if ws is None or ws.deleted_at is not None:
                raise NotFoundError("Workspace not found.")
            if ws.organization_id != tenant.organization_id:
                raise PermissionDeniedError("This workspace is outside your organization.")
            await self._assert_workspace_access(tenant, workspace_id)
            return self._to_workspace_read(ws)

    async def update_workspace(
        self,
        tenant: TenantContext,
        workspace_id: UUID,
        *,
        name: str | None,
        description: str | None,
    ) -> WorkspaceRead:
        if not tenant.allows(Permission.WORKSPACE_UPDATE):
            raise PermissionDeniedError("You cannot update this workspace.")
        async with self._database.transaction() as session:
            ws = await WorkspaceRepository(session).get_by_id(workspace_id)
            if ws is None or ws.deleted_at is not None:
                raise NotFoundError("Workspace not found.")
            if ws.organization_id != tenant.organization_id:
                raise PermissionDeniedError("This workspace is outside your organization.")
            await self._assert_workspace_access(tenant, workspace_id)
            if name:
                ws.name = name.strip()
            if description is not None:
                ws.description = description
            await self._audit.write(
                action="workspace.updated",
                resource_type="workspace",
                resource_id=str(ws.id),
                organization_id=ws.organization_id,
                workspace_id=ws.id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
            )
            return self._to_workspace_read(ws)

    async def archive_workspace(self, tenant: TenantContext, workspace_id: UUID) -> None:
        if not tenant.allows(Permission.WORKSPACE_DELETE):
            raise PermissionDeniedError("You cannot archive this workspace.")
        async with self._database.transaction() as session:
            ws = await WorkspaceRepository(session).get_by_id(workspace_id)
            if ws is None or ws.deleted_at is not None:
                raise NotFoundError("Workspace not found.")
            if ws.organization_id != tenant.organization_id:
                raise PermissionDeniedError("This workspace is outside your organization.")
            await self._assert_workspace_access(tenant, workspace_id)
            ws.deleted_at = utcnow()
            await self._audit.write(
                action="workspace.archived",
                resource_type="workspace",
                resource_id=str(ws.id),
                organization_id=ws.organization_id,
                workspace_id=ws.id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
            )

    async def delete_workspace(self, tenant: TenantContext, workspace_id: UUID) -> None:
        if not tenant.allows(Permission.WORKSPACE_DELETE):
            raise PermissionDeniedError("You cannot delete this workspace.")
        async with self._database.transaction() as session:
            ws = await WorkspaceRepository(session).get_by_id(workspace_id)
            if ws is None:
                raise NotFoundError("Workspace not found.")
            if ws.organization_id != tenant.organization_id:
                raise PermissionDeniedError("This workspace is outside your organization.")
            await self._assert_workspace_access(tenant, workspace_id)
            # safe: soft delete if referenced; here just soft delete
            ws.deleted_at = utcnow()
            await self._audit.write(
                action="workspace.deleted",
                resource_type="workspace",
                resource_id=str(ws.id),
                organization_id=ws.organization_id,
                workspace_id=ws.id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
            )

    async def add_workspace_member(
        self,
        tenant: TenantContext,
        workspace_id: UUID,
        *,
        user_id: UUID,
        role: Role,
    ) -> MembershipRead:
        if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
            raise PermissionDeniedError("You cannot manage workspace members.")
        async with self._database.transaction() as session:
            ws = await WorkspaceRepository(session).get_by_id(workspace_id)
            if ws is None or ws.deleted_at is not None:
                raise NotFoundError("Workspace not found.")
            if ws.organization_id != tenant.organization_id:
                raise PermissionDeniedError("This workspace is outside your organization.")
            await self._assert_workspace_access(tenant, workspace_id)
            user = await UserRepository(session).get_by_id(user_id)
            if user is None:
                raise NotFoundError("User not found.")
            # ensure org membership exists
            existing_org = await MembershipRepository(session).get_for_user_and_organization(user_id, ws.organization_id)
            if existing_org is None:
                await MembershipRepository(session).add(
                    Membership(user_id=user_id, organization_id=ws.organization_id, workspace_id=None, role=Role.MEMBER)
                )
            membership = await MembershipRepository(session).add(
                Membership(user_id=user_id, organization_id=ws.organization_id, workspace_id=workspace_id, role=role)
            )
            await self._audit.write(
                action="workspace.member_added",
                resource_type="membership",
                resource_id=str(membership.id),
                organization_id=ws.organization_id,
                workspace_id=workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"member_user_id": str(user_id), "role": role.value},
            )
            return self._to_membership_read(membership)

    async def remove_workspace_member(
        self, tenant: TenantContext, workspace_id: UUID, user_id: UUID
    ) -> None:
        if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
            raise PermissionDeniedError("You cannot manage workspace members.")
        async with self._database.transaction() as session:
            ws = await WorkspaceRepository(session).get_by_id(workspace_id)
            if ws is None or ws.organization_id != tenant.organization_id:
                raise PermissionDeniedError("This workspace is outside your organization.")
            await self._assert_workspace_access(tenant, workspace_id)
            memberships = await MembershipRepository(session).list_for_organization(ws.organization_id)
            for m in memberships:
                if m.workspace_id == workspace_id and m.user_id == user_id and m.is_active:
                    m.is_active = False
            await self._audit.write(
                action="workspace.member_removed",
                resource_type="membership",
                organization_id=ws.organization_id,
                workspace_id=workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"member_user_id": str(user_id)},
            )

    async def update_workspace_member_role(
        self, tenant: TenantContext, workspace_id: UUID, user_id: UUID, role: Role
    ) -> None:
        if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
            raise PermissionDeniedError("You cannot manage workspace members.")
        async with self._database.transaction() as session:
            ws = await WorkspaceRepository(session).get_by_id(workspace_id)
            if ws is None or ws.organization_id != tenant.organization_id:
                raise PermissionDeniedError("This workspace is outside your organization.")
            await self._assert_workspace_access(tenant, workspace_id)
            memberships = await MembershipRepository(session).list_for_organization(ws.organization_id)
            for m in memberships:
                if m.workspace_id == workspace_id and m.user_id == user_id and m.is_active:
                    m.role = role
            await self._audit.write(
                action="workspace.member_role_changed",
                resource_type="membership",
                organization_id=ws.organization_id,
                workspace_id=workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"member_user_id": str(user_id), "role": role.value},
            )

    # ------------------------------------------------- organization members
    async def update_org_member_role(
        self, tenant: TenantContext, organization_id: UUID, user_id: UUID, role: Role
    ) -> None:
        await self._assert_org_access(tenant, organization_id)
        if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
            raise PermissionDeniedError("You cannot manage organization members.")
        if role is Role.SUPER_ADMIN and tenant.role is not Role.SUPER_ADMIN:
            raise PermissionDeniedError("Only a super admin can grant the super admin role.")
        async with self._database.transaction() as session:
            memberships = await MembershipRepository(session).list_for_organization(organization_id)
            for m in memberships:
                if m.user_id == user_id and m.is_active:
                    m.role = role
            # also update any workspace memberships? keep org-level only
            await self._audit.write(
                action="organization.member_role_changed",
                resource_type="membership",
                organization_id=organization_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"member_user_id": str(user_id), "role": role.value},
            )

    async def remove_org_member(self, tenant: TenantContext, organization_id: UUID, user_id: UUID) -> None:
        await self._assert_org_access(tenant, organization_id)
        if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
            raise PermissionDeniedError("You cannot manage organization members.")
        async with self._database.transaction() as session:
            memberships = await MembershipRepository(session).list_for_organization(organization_id)
            for m in memberships:
                if m.user_id == user_id:
                    m.is_active = False
            await RefreshTokenRepository(session).revoke_all_for_user(user_id, at=utcnow())
            await self._audit.write(
                action="organization.member_removed",
                resource_type="membership",
                organization_id=organization_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"member_user_id": str(user_id)},
            )

    # ----------------------------------------------------- invitations
    async def create_invitation(
        self,
        tenant: TenantContext,
        *,
        organization_id: UUID | None,
        workspace_id: UUID | None,
        email: str,
        role: Role,
        expires_in_days: int,
        ip_address: str | None = None,
    ) -> InvitationRead:
        org_id = organization_id or tenant.organization_id
        await self._assert_org_access(tenant, org_id)
        if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
            raise PermissionDeniedError("You cannot invite members.")
        if role is Role.SUPER_ADMIN and tenant.role is not Role.SUPER_ADMIN:
            raise PermissionDeniedError("Only a super admin can invite a super admin.")
        if role.rank > tenant.role.rank:
            raise PermissionDeniedError("You cannot invite with a higher role than your own.")

        normalized = normalize_email(email)
        async with self._database.transaction() as session:
            org = await OrganizationRepository(session).get_by_id(org_id)
            if org is None or org.deleted_at is not None:
                raise NotFoundError("Organization not found.")
            target_workspace_id = workspace_id or tenant.workspace_id
            if target_workspace_id is not None:
                ws = await WorkspaceRepository(session).get_by_id(target_workspace_id)
                if ws is None or ws.organization_id != org_id:
                    raise PermissionDeniedError("This workspace is outside your organization.")

            invitations = InvitationRepository(session)
            existing = await invitations.get_pending_for_email(org_id, normalized)
            if existing is not None and existing.expires_at > utcnow():
                raise ConflictError("An active invitation already exists for this email.", code="duplicate_invitation")

            raw_token = secrets.token_urlsafe(32)
            invitation = await invitations.add(
                Invitation(
                    organization_id=org_id,
                    workspace_id=target_workspace_id,
                    email=normalized,
                    role=role,
                    invited_by=tenant.user_id,
                    token_hash=_token_hash(raw_token),
                    status=InvitationStatus.PENDING,
                    expires_at=utcnow() + timedelta(days=expires_in_days),
                )
            )
            await self._audit.write(
                action="invitation.created",
                resource_type="invitation",
                resource_id=str(invitation.id),
                organization_id=org_id,
                workspace_id=target_workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
                detail={"invited_email": normalized, "role": role.value},
            )
            issued_token = raw_token if self._environment in {"development", "test"} else None
            return InvitationRead(
                id=invitation.id,
                organization_id=invitation.organization_id,
                workspace_id=invitation.workspace_id,
                email=invitation.email,
                role=invitation.role,
                status=invitation.status.value if hasattr(invitation.status, "value") else str(invitation.status),
                expires_at=invitation.expires_at,
                created_at=invitation.created_at,
                token=issued_token,
            )

    async def list_invitations(self, tenant: TenantContext, organization_id: UUID | None = None) -> list[InvitationRead]:
        org_id = organization_id or tenant.organization_id
        await self._assert_org_access(tenant, org_id)
        if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
            raise PermissionDeniedError("You cannot view invitations.")
        async with self._database.read_only() as session:
            invitations = await InvitationRepository(session).list_for_organization(org_id)
            return [
                InvitationRead(
                    id=inv.id,
                    organization_id=inv.organization_id,
                    workspace_id=inv.workspace_id,
                    email=inv.email,
                    role=inv.role,
                    status=inv.status.value if hasattr(inv.status, "value") else str(inv.status),
                    expires_at=inv.expires_at,
                    created_at=inv.created_at,
                    token=None,
                )
                for inv in invitations
            ]

    async def revoke_invitation(self, tenant: TenantContext, invitation_id: UUID) -> None:
        async with self._database.transaction() as session:
            inv = await InvitationRepository(session).get_by_id(invitation_id)
            if inv is None:
                raise NotFoundError("Invitation not found.")
            if inv.organization_id != tenant.organization_id:
                raise PermissionDeniedError("This invitation is outside your organization.")
            if not tenant.allows(Permission.ORG_MANAGE_MEMBERS):
                raise PermissionDeniedError("You cannot revoke invitations.")
            inv.status = InvitationStatus.REVOKED
            await self._audit.write(
                action="invitation.revoked",
                resource_type="invitation",
                resource_id=str(inv.id),
                organization_id=inv.organization_id,
                workspace_id=inv.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
            )

    async def accept_invitation(
        self,
        *,
        token: str,
        user_id: UUID | None,
        email: str | None,
        full_name: str | None,
        password: str | None,
        ip_address: str | None = None,
    ) -> MembershipRead:
        presented_hash = _token_hash(token)
        async with self._database.transaction() as session:
            inv = await InvitationRepository(session).get_by_token_hash(presented_hash)
            now = utcnow()
            if inv is None or inv.status != InvitationStatus.PENDING or inv.expires_at <= now:
                raise AuthenticationError("The invitation is invalid or expired.", code="invitation_invalid")
            # resolve user
            users = UserRepository(session)
            user = None
            if user_id is not None:
                user = await users.get_by_id(user_id)
            if user is None and email is not None:
                user = await users.get_by_email(normalize_email(email))
            if user is None:
                email = email or inv.email
                if not email:
                    raise ValidationError("Email is required to accept an invitation.")
                normalized = normalize_email(email)
                if normalized != inv.email:
                    raise PermissionDeniedError("The invitation email does not match.")
                if not password:
                    raise ValidationError("A password is required for a new account.")
                validate_password_strength(password, email=normalized)
                user = await users.add(
                    User(
                        email=normalized,
                        full_name=(full_name or normalized.split("@")[0]).strip(),
                        password_hash=hash_password(password),
                        is_active=True,
                        is_verified=True,
                        password_changed_at=now,
                    )
                )
            else:
                if user.email.lower() != inv.email.lower():
                    raise PermissionDeniedError("The invitation email does not match your account.")

            # org membership
            memberships = MembershipRepository(session)
            existing = await memberships.get_for_user_and_organization(user.id, inv.organization_id)
            if existing is None:
                membership = await memberships.add(
                    Membership(
                        user_id=user.id,
                        organization_id=inv.organization_id,
                        workspace_id=inv.workspace_id,
                        role=inv.role,
                    )
                )
            else:
                existing.role = inv.role
                existing.is_active = True
                if inv.workspace_id:
                    existing.workspace_id = inv.workspace_id
                membership = existing
                await session.flush()

            # workspace membership
            if inv.workspace_id is not None:
                ws_membership = await memberships.get_for_user_and_workspace(user.id, inv.workspace_id)
                if ws_membership is None:
                    await memberships.add(
                        Membership(
                            user_id=user.id,
                            organization_id=inv.organization_id,
                            workspace_id=inv.workspace_id,
                            role=inv.role,
                        )
                    )

            inv.status = InvitationStatus.ACCEPTED
            inv.accepted_at = now
            inv.accepted_by = user.id

            await self._audit.write(
                action="invitation.accepted",
                resource_type="invitation",
                resource_id=str(inv.id),
                organization_id=inv.organization_id,
                workspace_id=inv.workspace_id,
                actor_id=user.id,
                actor_email=user.email,
            )
            return self._to_membership_read(membership)

    async def reject_invitation(self, tenant: TenantContext, invitation_id: UUID) -> None:
        async with self._database.transaction() as session:
            inv = await InvitationRepository(session).get_by_id(invitation_id)
            if inv is None:
                raise NotFoundError("Invitation not found.")
            if inv.email.lower() != tenant.email.lower():
                raise PermissionDeniedError("You cannot reject this invitation.")
            inv.status = InvitationStatus.REVOKED
            await self._audit.write(
                action="invitation.rejected",
                resource_type="invitation",
                resource_id=str(inv.id),
                organization_id=inv.organization_id,
                workspace_id=inv.workspace_id,
                actor_id=tenant.user_id,
                actor_email=tenant.email,
            )

    # ------------------------------------------------------------ mapping
    @staticmethod
    def _to_user_read(user: User) -> UserRead:
        return UserRead(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            is_active=user.is_active,
            is_verified=user.is_verified,
            created_at=user.created_at,
            last_login_at=user.last_login_at,
        )

    @staticmethod
    def _to_org_read(organization: Organization) -> OrganizationRead:
        return OrganizationRead(
            id=organization.id,
            name=organization.name,
            slug=organization.slug,
            created_at=organization.created_at,
        )

    @staticmethod
    def _to_workspace_read(workspace: Workspace) -> WorkspaceRead:
        return WorkspaceRead(
            id=workspace.id,
            organization_id=workspace.organization_id,
            name=workspace.name,
            slug=workspace.slug,
            description=workspace.description,
            created_at=workspace.created_at,
        )

    @staticmethod
    def _to_membership_read(membership: Membership) -> MembershipRead:
        return MembershipRead(
            id=membership.id,
            user_id=membership.user_id,
            organization_id=membership.organization_id,
            workspace_id=membership.workspace_id,
            role=membership.role,
            created_at=membership.created_at,
        )


def session_expiry(expires_in: int) -> datetime:
    return utcnow() + timedelta(seconds=expires_in)


def to_user_read(user: User) -> UserRead:
    """Public mapping helper used by the API layer."""
    return IdentityService._to_user_read(user)


def to_organization_read(organization: Organization) -> OrganizationRead:
    return IdentityService._to_org_read(organization)


def to_workspace_read(workspace: Workspace) -> WorkspaceRead:
    return IdentityService._to_workspace_read(workspace)


def to_membership_read(membership: Membership) -> MembershipRead:
    return IdentityService._to_membership_read(membership)


__all__ = [
    "AuthenticatedSession",
    "IdentityService",
    "session_expiry",
    "to_membership_read",
    "to_organization_read",
    "to_user_read",
    "to_workspace_read",
]
