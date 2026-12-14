# Prerequisites

| Requirement | Why | Check |
| --- | --- | --- |
| Python 3.12 | Backend runtime | `python --version` |
| Node.js 20.9+ | Next.js 16 requires it | `node --version` |
| npm | Frontend packages | `npm --version` |
| Git | Clone and update | `git --version` |
| Free port 8000 | API | `Get-NetTCPConnection -LocalPort 8000` |
| Free port 3000 | Dashboard | `Get-NetTCPConnection -LocalPort 3000` |
| Disk | Dependencies and uploads | about 1.5 GB plus data |

Optional: PostgreSQL 16 with pgvector, Ollama, Tesseract for OCR. None is needed
for the default local setup.

## Related

* [Windows installation](windows-installation.md)
* [Environment variables](environment-variables.md)
