# ADR 0001 — Modular monolith before microservices

Status: accepted (2026-12-10)

## Context

The brief names nine services. The target machine is a 16 GB CPU-only laptop
without Docker. Running nine Python processes, a broker and PostgreSQL would
consume the memory and time available for actual development.

## Decision

Implement nine bounded contexts as Python packages under `services/`, composed by
one FastAPI process (`services/api-gateway`). Each context has
`application/`, `infrastructure/` and explicit ports. Nothing shares ORM objects
across boundaries.

## Consequences

* One process, one database, one `pip install`; tests run in ~15 s.
* Boundaries are enforced by conventions and imports, not by the network. A
  future split needs an HTTP or broker adapter per port, which already exist as
  protocols.
* Scale-out requires a worker queue and a distributed rate limiter; both are
  documented gaps.
