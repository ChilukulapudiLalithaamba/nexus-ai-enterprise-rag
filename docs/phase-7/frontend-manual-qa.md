# Frontend Manual QA

Date: 2026-12-11
Browser automation status: **Not available in this run.** The preview/browser tool was not available, so interactive browser workflows were **not executed**. Do not treat any item below as passed unless marked with actual evidence.

Static checks that did pass:

- `npm run lint`: 0 errors, 4 warnings.
- `npm run typecheck`: passed.
- `npm test`: 6 passed.
- `npm run build`: passed.
- Dev server started successfully at `http://127.0.0.1:3000`.
- Backend API started successfully at `http://127.0.0.1:8000`.

## Manual Test Cases

Status legend: `PASS`, `PARTIAL`, `NOT VERIFIED`, `FAIL`, `NOT IMPLEMENTED`

### Authentication

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Login with valid credentials | NOT VERIFIED | Browser automation unavailable |
| Logout | NOT VERIFIED | Browser automation unavailable |
| Invalid credentials | NOT VERIFIED | Browser automation unavailable |
| Token expiration behavior | NOT VERIFIED | Browser automation unavailable |
| Unauthorized page access | NOT VERIFIED | Browser automation unavailable |

### Dashboard

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Dashboard loads | NOT VERIFIED | Browser automation unavailable |
| Data accuracy | NOT VERIFIED | Browser automation unavailable |
| Empty state | NOT VERIFIED | Browser automation unavailable |
| API failure state | NOT VERIFIED | Browser automation unavailable |

### Knowledge library

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Document list | NOT VERIFIED | Browser automation unavailable |
| Upload | NOT VERIFIED | Browser automation unavailable |
| Upload validation | NOT VERIFIED | Browser automation unavailable |
| Document detail | NOT VERIFIED | Browser automation unavailable |
| Processing status | NOT VERIFIED | Browser automation unavailable |
| Search | NOT VERIFIED | Browser automation unavailable |
| Filtering | NOT VERIFIED | Browser automation unavailable |

### AI workspace

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Submit question | NOT VERIFIED | Browser automation unavailable |
| Receive answer (extractive provider) | NOT VERIFIED | Browser automation unavailable |
| Display citations | NOT VERIFIED | Browser automation unavailable |
| Open citation source | NOT VERIFIED | Browser automation unavailable |
| No-answer response | NOT VERIFIED | Browser automation unavailable |
| Provider failure | NOT VERIFIED | Browser automation unavailable |
| Loading and error states | NOT VERIFIED | Browser automation unavailable |

### Agent center

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Start workflow | NOT VERIFIED | Browser automation unavailable |
| View execution progress | NOT VERIFIED | Browser automation unavailable |
| View agent steps | NOT VERIFIED | Browser automation unavailable |
| Handle execution failure | NOT VERIFIED | Browser automation unavailable |
| Verify iteration limits | NOT VERIFIED | Browser automation unavailable |

### Human approvals

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| View pending approval | NOT VERIFIED | Browser automation unavailable |
| Approve | NOT VERIFIED | Browser automation unavailable |
| Reject | NOT VERIFIED | Browser automation unavailable |
| Permission restrictions | NOT VERIFIED | Browser automation unavailable |
| Workflow resume behavior | NOT VERIFIED | Browser automation unavailable |

### Evaluation

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Open evaluation dashboard | NOT VERIFIED | Browser automation unavailable |
| Run evaluation | NOT VERIFIED | Browser automation unavailable |
| View metrics | NOT VERIFIED | Browser automation unavailable |
| View evaluation history | NOT VERIFIED | Browser automation unavailable |
| Compare runs | NOT VERIFIED | Browser automation unavailable |

### Observability

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Open dashboard | NOT VERIFIED | Browser automation unavailable |
| View actual metrics | NOT VERIFIED | Browser automation unavailable |
| Search traces | NOT VERIFIED | Browser automation unavailable |
| Open trace detail | NOT VERIFIED | Browser automation unavailable |
| View errors and alerts | NOT VERIFIED | Browser automation unavailable |

### Administration

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Organization settings | NOT VERIFIED | Browser automation unavailable |
| Workspace settings | NOT VERIFIED | Browser automation unavailable |
| Members | NOT VERIFIED | Browser automation unavailable |
| Roles | NOT VERIFIED | Browser automation unavailable |
| Audit logs | NOT VERIFIED | Browser automation unavailable |
| User permissions | NOT VERIFIED | Browser automation unavailable |

### Responsive and accessibility

| Case | Status | Evidence/Notes |
| --- | --- | --- |
| Desktop layout | NOT VERIFIED | Browser automation unavailable |
| Tablet layout | NOT VERIFIED | Browser automation unavailable |
| Mobile layout | NOT VERIFIED | Browser automation unavailable |
| Keyboard navigation | NOT VERIFIED | Browser automation unavailable |
| Focus visibility | NOT VERIFIED | Browser automation unavailable |
| Form labels | NOT VERIFIED | Browser automation unavailable |
| Color contrast | NOT VERIFIED | Browser automation unavailable |
| Accessible names | NOT VERIFIED | Browser automation unavailable |
| Error announcements | NOT VERIFIED | Browser automation unavailable |

## Exact Manual Steps

1. Start backend: `python scripts/dev_api.py`
2. Start frontend: `cd apps/frontend && npm run dev`
3. Open `http://localhost:3000`.
4. Register a new account.
5. Upload `benchmarks/datasets/seed/retention-policy.txt`.
6. Wait for ingestion to complete.
7. Ask: "How long are customer documents retained?"
8. Verify cited answer and citation source.
9. Start an agent research workflow from `/research`.
10. Review an approval request from `/approvals`.
11. Run an evaluation from `/evaluation`.
12. Inspect traces and metrics from `/observability`.
13. Repeat at desktop, tablet and mobile widths.

## Defects

No browser defects were recorded because browser workflows were not executed. Static build and type checks passed.