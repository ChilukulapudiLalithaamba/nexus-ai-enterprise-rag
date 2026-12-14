# NEXUS AI documentation

This is the documentation index for the NEXUS AI platform. Every page describes
the code that exists in this repository. Features that are implemented but were
not executed in a real environment are marked **not verified**.

## Start here

| If you want to… | Read |
| --- | --- |
| Install on Windows | [Windows installation](setup/windows-installation.md) |
| Understand the system | [System architecture](architecture/system-architecture.md) |
| Learn the product | [Getting started](user-guide/getting-started.md) |
| See what was built and when | [Phase history](phases/phase-1-foundation.md) |
| Look up a feature | [Feature index](features/README.md) |
| Follow a workflow end to end | [Workflow index](workflows/README.md) |
| Call the API | [API overview](api/api-overview.md) |
| Operate and troubleshoot | [Troubleshooting](operations/troubleshooting.md) |
| Run the tests | [Testing guide](testing/testing-guide.md) |
| Check the release | [Phase 8 release](releases/phase-8-release.md) |
| Learn a term | [Glossary](glossary.md) |

## Documentation map

```text
docs/
├─ README.md                 this index
├─ glossary.md               technical terms
├─ architecture/             how the system is built
├─ phases/                   Phase 1 → 8 history
├─ features/                 one page per feature
├─ workflows/                end-to-end behaviour
├─ api/                      HTTP endpoints
├─ setup/                    installation and configuration
├─ user-guide/               how to use the dashboard
├─ operations/               running, logging, backup, security
├─ testing/                  automated and manual testing
└─ releases/                 release and verification records
```

## Conventions used here

* Paths and names come from the source code, not from design notes.
* **Implemented** means the code exists and the test suite covers it.
* **Verified** means it was executed during the final verification and produced
  the stated result.
* **Not verified** means it could not be executed here (for example PostgreSQL,
  Ollama, Docker or cloud deployment).
* Commands are written for Windows PowerShell; Linux and macOS notes are given
  where they differ.

## Related documents outside this folder

* [Root README](../README.md)
* [Contributing](../CONTRIBUTING.md)
* [API reference (detailed)](api/README.md)
* [Roadmap](roadmap.md)
* [Final engineering verification](releases/final-engineering-verification.md)
