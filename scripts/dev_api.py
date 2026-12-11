"""Start the API gateway without setting PYTHONPATH by hand.

Usage (Windows PowerShell or any OS)::

    python scripts/dev_api.py
    python scripts/dev_api.py --port 8001

The script puts every ``packages/*`` and ``services/*`` module root on
``sys.path`` and then runs uvicorn on the imported app object (no reload).
For auto-reload, set PYTHONPATH and use ``uvicorn app.main:app --reload`` as
shown in the README.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MODULE_ROOTS = (
    "packages/common",
    "packages/contracts",
    "packages/security",
    "packages/observability",
    "packages/ai-core",
    "services/api-gateway",
    "services/identity-service",
    "services/document-service",
    "services/ingestion-service",
    "services/embedding-service",
    "services/retrieval-service",
    "services/ai-orchestrator",
    "services/generation-service",
    "services/evaluation-service",
    "services/audit-service",
    "services/agent-service",
)


def configure_path() -> None:
    for relative in MODULE_ROOTS:
        module_root = str(ROOT / relative)
        if module_root not in sys.path:
            sys.path.insert(0, module_root)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the NEXUS AI API gateway")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--log-level", default="info")
    args = parser.parse_args()

    configure_path()

    import uvicorn
    from app.main import app

    uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
