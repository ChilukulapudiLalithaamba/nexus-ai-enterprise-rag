# Frontend setup

```powershell
cd D:\Projects
exus-ai-enterprise-ragppsrontend
npm ci
npm run dev
```

| Script | Purpose |
| --- | --- |
| `npm run dev` | Next.js development server on port 3000 |
| `npm run build` | Production build |
| `npm start` | Start a production build |
| `npm run lint` | ESLint |
| `npm run typecheck` | `tsc --noEmit` |
| `npm test` | Vitest |

## Configuration

Create `apps/frontend/.env.local` only when the defaults are wrong:

```text
NEXT_PUBLIC_API_URL=http://127.0.0.1:8000/api/v1
API_PROXY_TARGET=http://127.0.0.1:8000
# NEXT_ALLOWED_DEV_ORIGINS=preview.example.dev
```

With `NEXT_PUBLIC_API_URL=/api/v1`, the browser stays on the frontend origin and
Next.js rewrites `/api`, `/docs` and `/openapi.json` to the backend.

## Related

* [Frontend architecture](../architecture/frontend-architecture.md)
* [Frontend testing](../testing/frontend-testing.md)
