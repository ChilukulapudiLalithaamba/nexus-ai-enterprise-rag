# Administrator workflow

## Purpose

Show the tasks an organization or workspace administrator performs.

## Actors and permissions

`org_admin` / `workspace_admin`.

## Preconditions

An administrator account in an existing organization.

## Steps

1. Review the dashboard and readiness.
2. Add members or invitations on **Team** and set roles.
3. Create and rename workspaces on **Organization**.
4. Upload policy documents and confirm processing.
5. Set the approval policy through the API if the default is not suitable.
6. Review pending approvals.
7. Run evaluations after retrieval or content changes.
8. Review audit and observability pages.

## Internal flow

Each action uses the same permission checks and audit trail as any other request.

## Expected result

A managed tenant with correct access, approved results and measured quality.

## Common errors

`403` for actions above the role; `409` for state conflicts.

## Related

* [Roles and permissions](../features/roles-and-permissions.md)
* [Administration guide](../user-guide/administration-guide.md)
