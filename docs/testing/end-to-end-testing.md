# End-to-end testing

There is no browser automation suite in the repository. End-to-end verification
was performed manually and with a temporary API script.

## API end-to-end checks (27 checks, all passed)

* Health, readiness and API docs reachable.
* Register, organization and workspace created.
* Upload, ingestion and chunks.
* Grounded answer with a matching quote.
* Abstention for an unrelated question.
* Approval policy, agent pause, approval, completion and trace.
* Evaluation run with 11 metrics.
* Observability summary and traces.
* Viewer restrictions and cross-tenant denial.
* Unsupported upload, CORS, unauthenticated and invalid-token rejection.

## Browser checks (production build)

Login, documents upload, chat with citations, abstention, approvals page,
evaluation page, observability page, organization controls and settings dialog.

## How to repeat the browser checks

1. Start the API and the frontend.
2. Sign in with the demo account.
3. Follow [the first-time walkthrough](../workflows/first-time-setup.md).
4. Compare the result with the expected results in the user guide.

## Limits

These are manual checks, not an automated regression suite. Details are in the
[final engineering verification](../releases/final-engineering-verification.md).

## Related

* [Testing guide](testing-guide.md)
