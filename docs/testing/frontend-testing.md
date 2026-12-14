# Frontend testing

```powershell
cd appsrontend
npm run lint
npm run typecheck
npm test
npm run build
```

## Current tests

`src/lib/format.test.ts` and `src/lib/utils.test.ts` cover formatting and class
helpers with Vitest. API and page behavior is covered by the backend suite and by
manual browser verification.

## Manual browser checklist

1. Login and logout.
2. Workspace switch.
3. Document upload and status.
4. Chat answer with citation and feedback.
5. Abstention.
6. Research run and approval.
7. Evaluation run and comparison.
8. Observability counters.
9. Role-based visibility (viewer sees no upload or delete).

## Adding tests

* Put pure logic in `src/lib` so it can be tested without a browser.
* Use the existing Vitest setup; do not add a second test runner.
* Keep tests deterministic; do not call the live API.

## Related

* [Frontend architecture](../architecture/frontend-architecture.md)
* [Testing guide](testing-guide.md)
