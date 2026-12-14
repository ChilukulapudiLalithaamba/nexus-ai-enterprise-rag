# Phase 6 — Enterprise frontend

## Objective

Give every backend capability a usable, permission-aware screen.

## Problem being solved

An API-only platform is not a product. Teams need a dashboard for documents,
chat, research, approvals, evaluation and administration.

## Features implemented

* Authenticated application shell with sidebar, header, notifications and themes.
* Dashboard with documents, jobs, conversations and readiness.
* Knowledge library and document detail.
* Chat with citations, source preview and feedback.
* Search page.
* Research and approval center.
* Evaluation and observability pages.
* Audit and analytics pages.
* Team, organization and settings pages.
* Loading, empty, success and error states; form validation; duplicate-submit
  guards; role-based visibility.
* Invitation acceptance and password reset screens.

## Architecture and components

Next.js App Router with route groups `(auth)` and `(app)`, shared UI components,
providers for auth, theme and toasts, and a typed API client. `AuthProvider`
keeps tokens, profile and selected workspace and rebuilds the client when the
workspace changes.

## Backend implementation

The frontend calls the existing v1 API. No fake data layer exists in the code;
pages load real endpoints and show real errors.

## Frontend implementation

Pages under `apps/frontend/src/app/(app)` and components under
`apps/frontend/src/components`. State is local component state plus
`useResource`; there is no global data cache.

## Database models and migrations

No new tables; the UI reads the Phase 1–5 schema.

## APIs involved

Most v1 routes, grouped by page.

## Security and permissions

The UI hides actions the role cannot perform, and the API enforces the same
permissions. Tokens are stored in browser storage and attached by the client.

## Dependencies

next, react, react-dom, clsx, tailwind-merge, lucide-style inline icons.

## User-facing functionality

The complete dashboard.

## Input and output

Input: forms and file pickers. Output: rendered data with explicit states.

## How the feature connects to later phases

Phase 7 added evaluation and observability pages; Phase 8 documentation describes
them.

## How to run or test it

`cd apps/frontend; npm run lint; npm run typecheck; npm test; npm run build`

## Verification status

Build, typecheck, lint (0 errors) and 6 unit tests pass. Browser workflows were
verified for login, documents, chat with citations, abstention, approvals,
evaluation and observability. Role editing for a second member was not clicked
because the demo organization has one member.

## Known limitations

No end-to-end browser automation suite in the repository. Four React hook lint
warnings remain.

## Related

* [Frontend architecture](../architecture/frontend-architecture.md)
* [User guide](../user-guide/getting-started.md)
* [Phase 7](phase-7-evaluation-and-observability.md)
