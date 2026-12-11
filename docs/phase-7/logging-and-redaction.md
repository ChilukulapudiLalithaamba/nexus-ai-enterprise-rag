# Logging and redaction

## Structured logs

Logs are emitted as JSON with timestamp, level, logger, message, service, environment, request ID, correlation ID and trace ID when available.

## Redaction

`nexus_observability.logging.redact` masks sensitive keys such as passwords, tokens, API keys and secrets. Bearer tokens are masked in strings. Sensitive document contents and unredacted prompts must not be logged.

## Configuration

- `LOG_LEVEL`: DEBUG, INFO, WARNING, ERROR, CRITICAL.
- `LOG_JSON`: true for JSON logs, false for human-readable logs.
- `ENVIRONMENT`: development, test, production.
