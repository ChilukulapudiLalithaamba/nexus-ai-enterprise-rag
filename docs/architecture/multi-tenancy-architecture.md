# Multi-tenancy architecture

## Model

```text
Organization
├─ Membership (workspace_id = NULL)  → organization role
└─ Workspace
   ├─ Membership (workspace_id set)  → workspace role
   ├─ Documents → Versions → Chunks → Embeddings
   ├─ Conversations → Messages → Citations
   ├─ Agent executions → Steps → Approvals
   └─ Retrieval quality events
```

A user belongs to an organization through a membership. A membership can also be
scoped to one workspace. Roles are `super_admin`, `org_admin`, `workspace_admin`,
`member` and `viewer`.

## Resolution

1. The token identifies the user and organization.
2. `X-Workspace-ID` selects a workspace inside that organization.
3. `TenantContext.assert_workspace_access` and `assert_organization_access`
   reject any other id.
4. Services filter SQL by `organization_id` and `workspace_id`.

## Enforcement

* Permission checks run in the services (`tenant.require(Permission.X)`), so a
  crafted request cannot skip the UI.
* Cross-tenant object access returns `404`, which avoids confirming existence.
* Vector and lexical queries always include the tenant filters.
* Observability, audit and evaluation queries are tenant-scoped.

## Verified behaviour

* A second organization cannot read another tenant's document by id (`404`).
* Hybrid search in the second tenant returns none of the first tenant's chunks.
* A viewer can read documents and cannot upload (`403`).

## Related

* [Roles and permissions](../features/roles-and-permissions.md)
* [Retrieval security](retrieval-security.md)
* [Database architecture](database-architecture.md)
