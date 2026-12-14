# Testing guide

## Quick run

```powershell
.\.venv\Scripts\Activate.ps1
python -m pytest -q
python -m ruff check packages services tests scripts
python -m mypy packages services

cd appsrontend
npm run lint
npm run typecheck
npm test
npm run build
```

## Current results

| Check | Result |
| --- | --- |
| Backend tests | 315 passed |
| Ruff | All checks passed |
| Mypy | 177 files, no issues |
| Bandit (`-ll`) | No findings |
| pip-audit | No known vulnerabilities |
| Frontend lint | 0 errors, 4 warnings |
| Frontend typecheck | Pass |
| Frontend unit tests | 6 passed |
| Frontend build | Pass |
| Documentation links | Checked by `scripts/check_docs_links.py` |

These are the results of the recorded final verification; re-run the commands to
confirm on your machine.

## Test layout

| Folder | Contents |
| --- | --- |
| `tests/unit` | Pure logic and adapters |
| `tests/integration` | API + database flows on SQLite |
| `tests/security` | Boundary and isolation checks |
| `apps/frontend/src/**/*.test.ts` | Formatting and utility tests |

## Guides

* [Backend testing](backend-testing.md)
* [Frontend testing](frontend-testing.md)
* [Integration testing](integration-testing.md)
* [End-to-end testing](end-to-end-testing.md)
* [Security testing](security-testing.md)
