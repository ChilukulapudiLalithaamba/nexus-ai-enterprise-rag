# Viewer workflow

## Purpose

Show the read-only experience.

## Actors and permissions

`viewer`.

## Preconditions

Membership with the viewer role.

## Steps

1. Sign in and select a workspace.
2. Browse the library and read documents.
3. Ask questions and read citations.
4. Observe that upload, delete and member controls are absent.

## Internal flow

Viewer permissions are read plus search, chat and agent read. Upload and management calls return `403` even if sent directly.

## Expected result

Read-only access with grounded answers.

## Common errors

`403` on any write attempt.

## Related

* [Roles and permissions](../features/roles-and-permissions.md)
* [Settings guide](../user-guide/settings-guide.md)
