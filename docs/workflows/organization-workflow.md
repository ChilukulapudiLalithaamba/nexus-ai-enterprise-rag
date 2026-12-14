# Organization workflow

## Purpose

Show how an organization grows from one administrator to a team.

## Actors and permissions

`org_admin` for management; every member for reading.

## Preconditions

A user account exists.

## Steps

1. Register at `/register` (creates organization and default workspace).
2. Open **Team** and add a member directly, or create an invitation.
3. Share the invitation token with the invitee (development has no email).
4. The invitee opens `/accept-invitation`, sets a password, and joins.
5. An administrator changes roles or removes members on **Team**.
6. Open **Organization** to create or rename workspaces.

## Internal flow

Registration creates user, organization, organization membership and
workspace in one transaction. Invitations store a hashed token and expiry;
acceptance creates or promotes the membership. Every change writes an audit
event in the same transaction.

## Expected result

Members appear in the directory with the correct role and can sign in.

## Common errors

`409 email_taken`, `403` for a role above the caller's, `400` for an expired invitation.

## Related

* [Invitations](../features/invitations.md)
* [Administrator workflow](administrator-workflow.md)
