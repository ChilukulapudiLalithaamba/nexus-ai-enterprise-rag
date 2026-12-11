# Frontend architecture

## Stack

- Next.js 16 with the App Router.
- React 19 and TypeScript.
- Tailwind CSS 4 with design tokens in `apps/frontend/src/app/globals.css`.
- No additional UI framework; shared components live in `apps/frontend/src/components/ui`.

## Folder structure

- `src/app` - routes and layouts.
- `src/components/layout` - application shell and navigation.
- `src/components/providers` - auth, theme and toast providers.
- `src/components/ui` - reusable design-system components.
- `src/lib/api` - typed API client, session storage and domain types.
- `src/lib` - hooks, formatting and utilities.

## Design system

Shared components include buttons, inputs, selects, checkboxes, radio groups, cards,
dialogs, drawers, dropdown menus, tooltips, tabs, tables, pagination, search fields,
alerts, badges, skeletons, empty states, error states, error boundaries, confirm
dialogs and status indicators. Styling uses the CSS variables defined in
`globals.css`, so light and dark themes share the same component code.

## API client

`src/lib/api/client.ts` exposes one typed client created by `createApiClient`.
It adds authentication headers, the selected workspace header, error normalization,
and a single automatic refresh-token retry on `401` responses. Pages and components
should call this client instead of using `fetch` directly.

## Authentication

`AuthProvider` stores access and refresh tokens in browser storage, loads `/auth/me`,
exposes permission checks, and supports workspace selection through the
`X-Workspace-ID` header. Protected routes are handled by `app/(app)/layout.tsx`.
Forgot-password, reset-password and invitation-acceptance routes are available under
`app/(auth)`.

## Environment variables

- `NEXT_PUBLIC_API_URL` - API base URL.
- `API_PROXY_TARGET` - server-side proxy target used by Next.js rewrites.
- `NEXT_ALLOWED_DEV_ORIGINS` - extra dev asset origins.

## Local development

```powershell
cd apps/frontend
npm install
npm run dev
```

## Testing

```powershell
npm run lint
npm run typecheck
npm test
npm run build
```
