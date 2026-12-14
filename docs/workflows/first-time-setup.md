# First-time setup

## Purpose

Take a new developer from a clean machine to a working dashboard.

## Actors and permissions

Developer or evaluator with local administrator rights.

## Preconditions

Python 3.12 and Node.js 20.9+ are installed. The repository is cloned.

## Steps

1. `python -m venv .venv` then `.\.venv\Scripts\Activate.ps1`.
2. `pip install -r requirements-dev.txt`.
3. `Copy-Item .env.example .env` and set `SECRET_KEY` to 32+ random characters.
4. `python -m alembic upgrade head`.
5. In `apps/frontend`: `npm ci`.
6. Terminal 1: `python scripts\dev_api.py`.
7. Terminal 2: `cd apps\frontend; npm run dev`.
8. Optional: `python scripts\seed_demo.py` and read `.local-demo-credentials.txt`.
9. Open `http://localhost:3000`, sign in or register.

## Internal flow

The backend loads `.env` through Pydantic settings, builds the container,
checks the database and starts Uvicorn on 127.0.0.1:8000. The frontend starts
Next.js on port 3000 and rewrites `/api` to the backend. The first login returns
tokens and the profile with permissions.

## Expected result

The dashboard opens and `/health` returns 200.

## Common errors

* `python` not found → reinstall Python with PATH, or use `py -3.12`.
* Port in use → stop the old process by PID.
* `401` after sign-up → confirm the password policy and the API base URL.
* Blank page in a remote preview → set `NEXT_ALLOWED_DEV_ORIGINS` and restart.

## Related

* [Windows installation](../setup/windows-installation.md)
* [Getting started](../user-guide/getting-started.md)
