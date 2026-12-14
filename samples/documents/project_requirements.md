# Project Requirements (synthetic)

## Business goals

1. Give the support team one searchable knowledge base.
2. Answer policy questions with citations.
3. Reduce time spent searching for retention and security rules.

## Functional requirements

| Id | Requirement |
| --- | --- |
| FR-1 | Users sign in with email and password |
| FR-2 | Administrators manage members and roles |
| FR-3 | Users upload supported documents into a workspace |
| FR-4 | The system answers only from indexed workspace documents |
| FR-5 | Every answer shows quotations from the sources |
| FR-6 | The system refuses when evidence is missing |
| FR-7 | High-risk agent results require human approval |
| FR-8 | Evaluations compare retrieval strategies |

## Non-functional requirements

* Local deployment without paid services.
* Response time under 2 seconds for answers on a small corpus.
* Audit records for administrative actions.
* No cross-tenant data access.

## Out of scope

SSO, multi-factor authentication, connectors to external drives and mobile apps.
