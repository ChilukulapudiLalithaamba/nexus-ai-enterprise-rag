"""Database-level checks for the Phase 2 foundation models."""

from __future__ import annotations

import uuid
from datetime import timedelta

import pytest
from identity_service.infrastructure.models import (
    Invitation,
    Membership,
    Organization,
    PermissionRecord,
    RolePermission,
    RoleRecord,
    User,
    Workspace,
)
from nexus_common.enums import Role
from nexus_common.time import utcnow
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError


async def _seed_org_and_user(session):
    org = Organization(name="Acme", slug="acme")
    user = User(email="alice@acme.io", full_name="Alice", password_hash="x")
    session.add_all([org, user])
    await session.flush()
    workspace = Workspace(organization_id=org.id, name="Default", slug="default")
    session.add(workspace)
    await session.flush()
    return org, user, workspace


@pytest.mark.asyncio
async def test_organization_workspace_membership_relationship(container) -> None:
    async with container.database.transaction() as session:
        org, user, workspace = await _seed_org_and_user(session)
        membership = Membership(
            user_id=user.id,
            organization_id=org.id,
            workspace_id=workspace.id,
            role=Role.MEMBER,
        )
        session.add(membership)
        await session.flush()

        # Relationship traversal via foreign keys.
        loaded_org = await session.get(Organization, org.id)
        assert loaded_org is not None
        assert loaded_org.slug == "acme"

        loaded_ws = await session.get(Workspace, workspace.id)
        assert loaded_ws is not None
        assert loaded_ws.organization_id == org.id

        loaded_ms = await session.get(Membership, membership.id)
        assert loaded_ms is not None
        assert loaded_ms.user_id == user.id
        assert loaded_ms.organization_id == org.id
        assert loaded_ms.workspace_id == workspace.id


@pytest.mark.asyncio
async def test_unique_constraints_reject_duplicates(container) -> None:
    async with container.database.transaction() as session:
        org = Organization(name="Acme", slug="acme-unique")
        session.add(org)
        await session.flush()

        dup_org = Organization(name="Acme2", slug="acme-unique")
        session.add(dup_org)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()

    async with container.database.transaction() as session:
        org, user, workspace = await _seed_org_and_user(session)
        m1 = Membership(
            user_id=user.id, organization_id=org.id, workspace_id=workspace.id, role=Role.MEMBER
        )
        session.add(m1)
        await session.flush()

        m2 = Membership(
            user_id=user.id, organization_id=org.id, workspace_id=workspace.id, role=Role.VIEWER
        )
        session.add(m2)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()


@pytest.mark.asyncio
async def test_foreign_key_constraints(container) -> None:
    async with container.database.transaction() as session:
        # Workspace pointing at a missing organization must fail.
        ws = Workspace(organization_id=uuid.uuid4(), name="Orphan", slug="orphan")
        session.add(ws)
        with pytest.raises(IntegrityError):
            await session.flush()
        await session.rollback()


@pytest.mark.asyncio
async def test_rbac_catalog_seeded_and_consistent(container) -> None:
    async with container.database.read_only() as session:
        roles = (await session.execute(select(RoleRecord))).scalars().all()
        perms = (await session.execute(select(PermissionRecord))).scalars().all()
        grants = (await session.execute(select(RolePermission))).scalars().all()

        assert len(roles) == 5
        assert {r.name for r in roles} == {
            "super_admin", "org_admin", "workspace_admin", "member", "viewer"
        }
        assert len(perms) == 21
        assert {p.name for p in perms} >= {"agent:run", "agent:read", "approval:decide"}
        assert len(grants) > 0

        # Every grant references an existing role and permission.
        role_ids = {r.id for r in roles}
        perm_ids = {p.id for p in perms}
        for grant in grants:
            assert grant.role_id in role_ids
            assert grant.permission_id in perm_ids


@pytest.mark.asyncio
async def test_invitation_creation_and_tenant_scope(container) -> None:
    async with container.database.transaction() as session:
        org, user, workspace = await _seed_org_and_user(session)
        invitation = Invitation(
            organization_id=org.id,
            workspace_id=workspace.id,
            email="bob@acme.io",
            role=Role.VIEWER,
            invited_by=user.id,
            status="pending",
            expires_at=utcnow() + timedelta(days=7),
        )
        session.add(invitation)
        await session.flush()

        loaded = await session.get(Invitation, invitation.id)
        assert loaded is not None
        assert loaded.organization_id == org.id
        assert loaded.workspace_id == workspace.id
        assert loaded.email == "bob@acme.io"
        assert loaded.status == "pending"

        # Tenant scoping: invitation belongs to its organization.
        from sqlalchemy import select as _select

        rows = (
            await session.execute(
                _select(Invitation).where(Invitation.organization_id == org.id)
            )
        ).scalars().all()
        assert len(rows) == 1


@pytest.mark.asyncio
async def test_soft_delete_marker_on_user(container) -> None:
    async with container.database.transaction() as session:
        _, user, _ = await _seed_org_and_user(session)
        assert user.deleted_at is None
        user.deleted_at = utcnow()
        await session.flush()
        assert user.is_deleted is True
