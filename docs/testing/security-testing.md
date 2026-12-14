# Security testing

These are automated and manual checks, not a penetration test.

## Automated

* `tests/security/test_boundaries.py` checks package boundaries and unsafe calls.
* Auth tests cover password policy, lockout, refresh reuse and reset tokens.
* Retrieval security tests cover cross-tenant denial.
* Upload tests cover extension, signature, size and path traversal.
* Bandit scans `packages` and `services` at medium/high severity.
* pip-audit and npm audit check known dependency vulnerabilities.

## Manual API checks

| Check | Expected |
| --- | --- |
| No token | `401` |
| Invalid token | `401` |
| Viewer upload | `403` |
| Other tenant document | `404` |
| Other tenant search | no results |
| `.exe` upload | `415` |
| Unknown CORS origin | no allow header |
| 130 rapid requests | `429` after the budget |
| Logs | no tokens or passwords |
| Approval | no release without a decision |

All of the above passed in the final verification.

## Not covered

No load test, fuzzing, SAST platform, secret scanner or third-party penetration
test. No certification is claimed.

## Related

* [Security guidelines](../operations/security-guidelines.md)
* [Final verification](../releases/final-engineering-verification.md)
