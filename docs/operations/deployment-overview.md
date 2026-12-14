# Deployment overview

## Shape

* One API process (`uvicorn`, via `scripts/dev_api.py` or an ASGI server).
* One Next.js process (development or production build).
* One database (SQLite for single-user local; PostgreSQL + pgvector for shared).
* One storage directory (`data/documents`).

## Native deployment (recommended today)

1. Install Python 3.12 and Node.js on the server.
2. Create the virtual environment and install `requirements.txt`.
3. Set `.env` for production (strong secret, `AUTO_CREATE_TABLES=false`,
   restricted CORS and hosts).
4. Run `python -m alembic upgrade head`.
5. Start the API with an ASGI server on a private port.
6. Run `npm ci` and `npm run build`, then `npm start` for the frontend.
7. Put both behind a reverse proxy with TLS.

## PostgreSQL + pgvector

Set `DATABASE_URL=postgresql+asyncpg://...` and install the `vector` extension.
This path is implemented but **not verified** in this repository's environment.

## Docker (optional, not verified)

`docker-compose.yml`, `docker-compose.dev.yml` and
`infrastructure/docker/Dockerfile.api|frontend` exist. They were never built or
run here, and Docker is not required for local development. Do not treat them as
tested.

## Cloud

No cloud deployment has been performed. No uptime, scaling or cost claim is made.

## Checklist

* [ ] Strong `SECRET_KEY`
* [ ] `ENVIRONMENT=production`
* [ ] `AUTO_CREATE_TABLES=false`
* [ ] Migrations applied
* [ ] CORS and trusted hosts restricted
* [ ] TLS enabled
* [ ] Backups scheduled and restore tested
* [ ] Demo accounts removed or rotated

## Related

* [Security guidelines](security-guidelines.md)
* [Phase 8 release](../releases/phase-8-release.md)
* [Deployment architecture](../phase-8/deployment-architecture.md)
