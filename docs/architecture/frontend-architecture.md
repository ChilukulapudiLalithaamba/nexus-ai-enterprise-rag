# Frontend architecture

The dashboard is a Next.js 16 App Router application in `apps/frontend`, written
in TypeScript with Tailwind CSS 4.

## Structure

```text
src/
├─ app/
│  ├─ (auth)/            login, register, forgot/reset password, invitation
│  ├─ (app)/             authenticated shell and pages
│  └─ layout.tsx         global providers
├─ components/
│  ├─ layout/            sidebar, header, notifications, breadcrumbs
│  ├─ providers/         auth, theme, toast
│  └─ ui/                buttons, cards, inputs, dialogs, states
└─ lib/
   ├─ api/client.ts      typed API client
   ├─ api/types.ts       types mirroring the contracts
   ├─ api/session.ts     token and profile storage
   ├─ hooks.ts           useResource, errorMessage
   └─ format.ts          dates, bytes, durations
```

## Pages

| Route | Purpose |
| --- | --- |
| `/login`, `/register` | Sign in, create organization |
| `/forgot-password`, `/reset-password` | Password reset |
| `/accept-invitation` | Join an organization with a token |
| `/dashboard` | Documents, jobs, conversations, readiness |
| `/library` | Knowledge library cards |
| `/documents`, `/documents/[id]` | Upload, status, metadata, versions, chunks |
| `/chat` | Grounded Q&A with citations |
| `/search` | Retrieval search |
| `/research` | Agent runs and traces |
| `/approvals` | Pending and decided approvals |
| `/evaluation` | Datasets, runs, comparison |
| `/observability` | Traces, errors, alerts |
| `/audit` | Audit history |
| `/analytics` | Feedback and metrics |
| `/team` | Members, roles, invitations |
| `/organization` | Organization and workspaces |
| `/settings` | Profile, password, sessions, theme |
| `/health` | Readiness detail |

## State and data flow

`AuthProvider` stores tokens and the profile, selects the workspace, and builds
the API client with the current token and workspace id. `useResource` loads data
with loading, error and reload state. Forms validate locally and handle API
errors; duplicate submissions are blocked with loading flags.

## API access

`NEXT_PUBLIC_API_URL` defaults to `http://127.0.0.1:8000/api/v1`. With the
default proxy mode (`/api/v1`), Next.js rewrites requests to
`API_PROXY_TARGET`, so the browser stays on one origin and CORS is not needed.

## Related

* [Frontend deep dive](../frontend/architecture.md)
* [Frontend testing](../testing/frontend-testing.md)
