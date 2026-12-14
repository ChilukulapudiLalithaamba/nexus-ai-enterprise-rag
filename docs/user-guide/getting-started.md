# Getting started

This page is for a first-time user of the dashboard.

## Before you start

* The backend and frontend are running (see
  [Windows installation](../setup/windows-installation.md)).
* You have an account. Use the seeded demo account from
  `.local-demo-credentials.txt`, or create your own organization.

## Steps

1. Open `http://localhost:3000`. The login page appears.
2. Sign in, or select **Create an organization**.
3. The dashboard opens at **Overview**.
4. Select a workspace in the header if the organization has more than one.
5. Open **Documents** and upload a supported file.
6. Wait for the status badge to become `extracted` or `indexed`.
7. Open **AI workspace** and ask a question about the file.
8. Read the answer and its citations.
9. Try **Research & agents**, **Evaluation** and **Observability** when ready.

## What you should see

* A stat card for documents, jobs, conversations and readiness.
* An answer with a `grounded` badge and numbered citations.
* An abstention for questions the documents do not cover.

## If something fails

| Symptom | Meaning |
| --- | --- |
| `Cannot reach the API` | Backend stopped or wrong URL |
| Document failed | Unsupported content, scanned PDF or too little text |
| No citations | Evidence was missing; the answer abstained |

## Related

* [Dashboard guide](dashboard-guide.md)
* [Chat guide](chat-guide.md)
* [Glossary](../glossary.md)
