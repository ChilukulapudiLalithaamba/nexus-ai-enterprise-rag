# Security guidelines

## Deployment checklist

* Set a unique `SECRET_KEY` with 32+ random characters.
* Set `ENVIRONMENT=production` and `DEBUG=false`.
* Set `AUTO_CREATE_TABLES=false`; run Alembic.
* Restrict `CORS_ORIGINS` to real frontend origins.
* Set `TRUSTED_HOSTS` to real hostnames.
* Terminate TLS in front of the API.
* Keep `.env`, `data/` and demo credentials out of Git.
* Change or remove demo accounts.

## Application guarantees

* Argon2id password hashing and rotating refresh tokens.
* Tenant and workspace scoping on every service call.
* Permission checks on the server.
* Upload validation (extension, size, signature) and server-generated storage keys.
* Prompt injection treated as data; citation validation before release.
* Approval required when policy says so.
* Logs redact secrets; error messages are sanitized before storage.
* Rate limiting and request-body ceiling.

## What is not implemented

MFA, SSO, API keys, encryption at rest beyond disk encryption, SIEM export and
external secret management. No penetration test or certification is claimed.

## Reporting

Do not open a public issue with exploit details. Contact the maintainers
privately and include reproduction steps.

## Related

* [Authentication architecture](../architecture/authentication-architecture.md)
* [Multi-tenancy](../architecture/multi-tenancy-architecture.md)
* [Final verification](../releases/final-engineering-verification.md)
