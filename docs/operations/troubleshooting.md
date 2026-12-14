# Troubleshooting

## Startup

| Symptom | Cause | Fix |
| --- | --- | --- |
| `python` not found | PATH | Reinstall with PATH, or use `py -3.12` |
| Activation blocked | Execution policy | `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` |
| `SECRET_KEY must be at least 32 characters` | Short key | Generate one and update `.env` |
| `EADDRINUSE` | Old process | `Get-NetTCPConnection -LocalPort 8000` then stop that PID |
| `Cannot reach the API` | Backend down or wrong URL | Check `/health` and `NEXT_PUBLIC_API_URL` |

## Database

| Symptom | Fix |
| --- | --- |
| `no such table` | `python -m alembic upgrade head` |
| `alembic check` reports drift | Review models and create a migration only if real |
| Locked SQLite file | Stop the API before copying the database |

## AI

| Symptom | Fix |
| --- | --- |
| `/health/ready` shows `llm_provider: down` | Start Ollama or set `LLM_PROVIDER=extractive` |
| Answer says the model is unavailable | Same as above |
| Empty or poor results | Check index status and `EMBEDDING_PROVIDER` |
| Model download is too large | Use `llama3.2:3b`, or stay on extractive |

## Documents

| Symptom | Fix |
| --- | --- |
| `415` | Unsupported extension or signature |
| `413` | File above `MAX_UPLOAD_BYTES` |
| `failed` with `no_extractable_text` | Scanned PDF; enable OCR or upload text |
| `failed` with `no_chunks_produced` | File below `MIN_CHUNK_CHARS`; use fuller text |

## More

* [Setup troubleshooting](../setup/troubleshooting.md)
* [Troubleshooting in the setup guide](../setup/windows-installation.md#12-troubleshooting)
