"""Seed helpers for the RBAC catalog tables.

The Alembic migration (``0002_rbac_and_invitations``) seeds these tables for
production databases. This module provides the equivalent for the
``create_all`` development/test path, which never runs migrations. The seeder is
idempotent: it does nothing when the ``roles`` table already has rows.
"""

from __future__ import annotations

from uuid import uuid4

from nexus_common.enums import Permission, Role
from nexus_common.time import utcnow
from nexus_security.permissions import _ROLE_PERMISSIONS
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from identity_service.infrastructure.models import (
    PermissionRecord,
    RolePermission,
    RoleRecord,
)


async def seed_rbac_catalog(session: AsyncSession) -> None:
    """Populate roles, permissions and their grants if the catalog is empty."""
    existing = (await session.execute(select(RoleRecord).limit(1))).scalar_one_or_none()
    if existing is not None:
        return

    now = utcnow()
    rank_map = {
        Role.SUPER_ADMIN: 50,
        Role.ORG_ADMIN: 40,
        Role.WORKSPACE_ADMIN: 30,
        Role.MEMBER: 20,
        Role.VIEWER: 10,
    }

    role_id_by_name: dict[str, object] = {}
    for role in Role:
        record = RoleRecord(
            id=uuid4(),
            name=role.value,
            label=role.label,
            rank=rank_map[role],
            description=None,
            created_at=now,
            updated_at=now,
        )
        session.add(record)
        role_id_by_name[role.value] = record.id
    await session.flush()

    perm_id_by_name: dict[str, object] = {}
    for permission in Permission:
        perm_record = PermissionRecord(
            id=uuid4(),
            name=permission.value,
            description=None,
            created_at=now,
            updated_at=now,
        )
        session.add(perm_record)
        perm_id_by_name[permission.value] = perm_record.id
    await session.flush()

    for role, permissions in _ROLE_PERMISSIONS.items():
        for permission in permissions:
            session.add(
                RolePermission(
                    id=uuid4(),
                    role_id=role_id_by_name[role.value],
                    permission_id=perm_id_by_name[permission.value],
                )
            )
    await session.flush()


__all__ = ["seed_rbac_catalog"]
