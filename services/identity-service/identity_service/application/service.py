"""Identity application service.

Contains the authentication use-cases: registration, login, refresh-token
rotation, logout, profile, password change and membership management. HTTP and
database details stay outside this module.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
from uuid import UUID

from nexus_common.audit import AuditWriter, NullAuditWriter
from nexus_common.db.session import Database
from nexus_common.enums import Permission, Role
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

from identity_service.infrastructure.models import (
    Membership,
    Organization,
    RefreshToken,
    User,
    Workspace,
)
from identity_service.infrastructure.repositories import (
    MembershipRepository,
    OrganizationRepository,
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
    ) -> None:
        self._database = database
        self._jwt = jwt_service
        self._audit: AuditWriter = audit or NullAuditWriter()
        self._max_failed_logins = max_failed_logins
        self._lockout_minutes = lockout_minutes
        self._default_plan = default_plan

    # ------------------------------------------------------------- helpers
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
