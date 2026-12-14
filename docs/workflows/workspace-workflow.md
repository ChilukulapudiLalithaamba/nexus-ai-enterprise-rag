# Workspace workflow

## Purpose

Keep knowledge separated by team or topic.

## Actors and permissions

`org_admin` creates; every member selects a workspace they can access.

## Preconditions

The user belongs to an organization.

## Steps

1. Open **Organization** and create a workspace.
2. Select it in the header workspace switcher.
3. Upload documents and ask questions inside it.
4. Rename or archive it from **Organization** when no longer needed.

## Internal flow

The selected workspace id is stored in the browser and sent as
`X-Workspace-ID`. The gateway validates it against the token's organization and
builds the tenant context. Every service filters by that workspace.

## Expected result

Documents, chats and evaluations belong to the selected workspace only.

## Common errors

`409` duplicate slug, `403` without permission, `404` outside the organization.

## Related

* [Workspace management](../features/workspace-management.md)
* [Member workflow](member-workflow.md)
