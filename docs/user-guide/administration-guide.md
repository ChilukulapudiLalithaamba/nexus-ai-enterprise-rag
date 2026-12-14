# Administration guide

## Members and roles

* **Team** lists members. Change a role in the row selector.
* **Remove** revokes the member's sessions and removes access.
* **Invite by email** creates a single-use invitation.

## Workspaces

* **Organization** creates, renames and archives workspaces.
* The header switcher changes the active workspace.

## Approval policy

View and change it through `GET/PUT /agents/approval-policy`
(`workspace:update` required). The dashboard shows the queue, not the policy
editor.

## Quality

* Run evaluations after content or retrieval changes.
* Review audit and observability pages.
* Keep `SECRET_KEY` private and rotate it if exposed.

## Related

* [Administrator workflow](../workflows/administrator-workflow.md)
* [Security guidelines](../operations/security-guidelines.md)
