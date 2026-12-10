"""Add RBAC catalog tables and invitations.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-10

Adds the relational models requested for the database foundation phase that
were not part of the initial schema:

* ``roles``            - canonical role catalog (mirrors the ``Role`` enum).
* ``permissions``      - canonical permission catalog (mirrors ``Permission``).
* ``role_permissions`` - role -> permission grant matrix.
* ``invitations``      - pending invitations to join an organization/workspace.

The role/permission catalogs are seeded with the values defined by the
in-code enums so the database stays a queryable, auditable copy of the
authorization matrix. The in-code enums remain the runtime source of truth.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from nexus_common.enums import Permission, Role

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ROLE_VALUES = ("super_admin", "org_admin", "workspace_admin", "member", "viewer")
INVITATION_STATUS = ("pending", "accepted", "revoked", "expired")


def upgrade() -> None:
    # --------------------------------------------------------------- roles
    op.create_table(
        "roles",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(32), nullable=False),
        sa.Column("label", sa.String(80), nullable=False),
        sa.Column("rank", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_roles"),
    )
    op.create_index("ix_roles_name", "roles", ["name"], unique=True)

    # ---------------------------------------------------------- permissions
    op.create_table(
        "permissions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("description", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_permissions"),
    )
    op.create_index("ix_permissions_name", "permissions", ["name"], unique=True)

    # ----------------------------------------------------- role_permissions
    op.create_table(
        "role_permissions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("role_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("permission_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name="fk_role_permissions_role_id_roles", ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["permission_id"],
            ["permissions.id"],
            name="fk_role_permissions_permission_id_permissions",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_role_permissions"),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_pair"),
    )
    op.create_index("ix_role_permissions_role_id", "role_permissions", ["role_id"])
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])

    # ----------------------------------------------------------- invitations
    op.create_table(
        "invitations",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("organization_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("workspace_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column(
            "role",
            sa.Enum(*ROLE_VALUES, name="role", native_enum=False, length=32),
            nullable=False,
        ),
        sa.Column("invited_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("token_hash", sa.String(64), nullable=True),
        sa.Column(
            "status",
            sa.Enum(*INVITATION_STATUS, name="invitation_status", native_enum=False, length=16),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name="fk_invitations_organization_id_organizations",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["workspace_id"],
            ["workspaces.id"],
            name="fk_invitations_workspace_id_workspaces",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["invited_by"],
            ["users.id"],
            name="fk_invitations_invited_by_users",
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["accepted_by"],
            ["users.id"],
            name="fk_invitations_accepted_by_users",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_invitations"),
    )
    op.create_index("ix_invitations_organization_id", "invitations", ["organization_id"])
    op.create_index("ix_invitations_email", "invitations", ["email"])
    op.create_index("ix_invitations_status", "invitations", ["status"])

    # ------------------------------------------------ seed role/permission
    # Seed roles.
    roles_table = sa.table(
        "roles",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("label", sa.String),
        sa.column("rank", sa.Integer),
        sa.column("description", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    from uuid import uuid4

    from nexus_common.time import utcnow

    now = utcnow()
    role_rows = []
    rank_map = {
        Role.SUPER_ADMIN: 50,
        Role.ORG_ADMIN: 40,
        Role.WORKSPACE_ADMIN: 30,
        Role.MEMBER: 20,
        Role.VIEWER: 10,
    }
    role_id_by_name: dict[str, object] = {}
    for role in Role:
        rid = uuid4()
        role_id_by_name[role.value] = rid
        role_rows.append(
            {
                "id": rid,
                "name": role.value,
                "label": role.label,
                "rank": rank_map[role],
                "description": None,
                "created_at": now,
                "updated_at": now,
            }
        )
    op.bulk_insert(roles_table, role_rows)

    # Seed permissions.
    perms_table = sa.table(
        "permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("name", sa.String),
        sa.column("description", sa.String),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    perm_id_by_name: dict[str, object] = {}
    perm_rows = []
    for permission in Permission:
        pid = uuid4()
        perm_id_by_name[permission.value] = pid
        perm_rows.append(
            {
                "id": pid,
                "name": permission.value,
                "description": None,
                "created_at": now,
                "updated_at": now,
            }
        )
    op.bulk_insert(perms_table, perm_rows)

    # Seed role -> permission grants from the in-code matrix.
    from nexus_security.permissions import _ROLE_PERMISSIONS

    rp_table = sa.table(
        "role_permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    rp_rows = []
    for role, permissions in _ROLE_PERMISSIONS.items():
        for permission in permissions:
            rp_rows.append(
                {
                    "id": uuid4(),
                    "role_id": role_id_by_name[role.value],
                    "permission_id": perm_id_by_name[permission.value],
                }
            )
    if rp_rows:
        op.bulk_insert(rp_table, rp_rows)


def downgrade() -> None:
    op.drop_index("ix_invitations_status", table_name="invitations")
    op.drop_index("ix_invitations_email", table_name="invitations")
    op.drop_index("ix_invitations_organization_id", table_name="invitations")
    op.drop_table("invitations")
    op.drop_index("ix_role_permissions_permission_id", table_name="role_permissions")
    op.drop_index("ix_role_permissions_role_id", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_index("ix_permissions_name", table_name="permissions")
    op.drop_table("permissions")
    op.drop_index("ix_roles_name", table_name="roles")
    op.drop_table("roles")