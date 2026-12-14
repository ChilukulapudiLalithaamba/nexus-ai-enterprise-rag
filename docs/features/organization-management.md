# Organization management

## 1. Purpose

Show the current organization and allow organization-level changes.

## 2. User access

All members read; `org:update` edits; `org:manage_members` creates workspaces in the UI.

## 3. Where to find it

**Organization** page (`/organization`).

## 4. Frontend implementation

`app/(app)/organization/page.tsx`: organization card, organization list, workspace list with rename and archive.

## 5. Backend implementation

`app/api/v1/organizations.py`; `identity_service` organization methods.

## 6. Database implementation

`organizations`, `workspaces`.

## 7. API integration

`GET /organizations`, `POST /organizations`, `GET/PATCH/DELETE /organizations/{id}`.

## 8. Workflow

Load profile organization → list organizations the user belongs to → edit or delete when permitted.

## 9. Inputs and outputs

Update body `{"name":"New name"}`. Delete returns `204`.

## 10. Dependencies

Identity service, permission checks.

## 11. How to use

1. Open **Organization**. 2. Review the tenant. 3. Create a workspace at the bottom of the workspace card.

## 12. Error handling

`403` when the role lacks the permission; `404` for another tenant's organization.

## 13. Security

Organization access is asserted before every read or write.

## 14. Testing

`tests/integration/test_phase2_management.py`. Organization page verified in the browser.

## 15. Limitations

The UI does not expose organization delete or rename yet.

## Related

* [Organization workflow](../workflows/organization-workflow.md)
* [Workspace management](workspace-management.md)
