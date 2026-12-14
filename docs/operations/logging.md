# Logging

The backend writes structured JSON logs when `LOG_JSON=true`.

```json
{"timestamp":"...","level":"INFO","logger":"app.main","message":"application starting",
 "service":"nexus-api-gateway","environment":"development","request_id":"...",
 "correlation_id":"...","trace_id":"..."}
```

## Rules

* Never log passwords, tokens or secrets.
* Log metadata and identifiers, not document text.
* Use `request_id` to join a client report with server logs.
* Errors are classified (`database`, `llm_provider`, `validation`, …).

## Levels

Set `LOG_LEVEL=DEBUG` for local debugging; keep `INFO` or higher elsewhere.

## Related

* [Observability](../features/observability.md)
* [Logging and redaction deep dive](../phase-7/logging-and-redaction.md)
