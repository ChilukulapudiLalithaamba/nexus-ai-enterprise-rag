"""Create a demo organization, index the seed corpus and run an evaluation.

This is an honest end-to-end check of the pipeline, not fake data: it uploads the
three files in ``benchmarks/datasets/seed`` through the real document service,
runs real ingestion (chunking + embeddings), asks real questions, and prints the
metric values that were actually computed.

Usage::

    python scripts/seed_demo.py
    python scripts/seed_demo.py --reset      # delete data/ before seeding

Credentials printed at the end work against the local API.
"""

from __future__ import annotations

import argparse
import asyncio
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for relative in (
    "packages/common",
    "packages/contracts",
    "packages/security",
    "packages/observability",
    "packages/ai-core",
    "services/api-gateway",
    "services/identity-service",
    "services/document-service",
    "services/ingestion-service",
    "services/retrieval-service",
    "services/ai-orchestrator",
    "services/generation-service",
    "services/evaluation-service",
    "services/audit-service",
):
    path = str(ROOT / relative)
    if path not in sys.path:
        sys.path.insert(0, path)

from app.core.config import Settings  # noqa: E402
from app.core.container import Container  # noqa: E402
from nexus_contracts.auth import RegisterRequest  # noqa: E402
from nexus_contracts.chat import ChatQueryRequest  # noqa: E402
from nexus_contracts.evaluation import EvalRunRequest  # noqa: E402
from nexus_security.tenant import TenantContext  # noqa: E402

DEMO_EMAIL = "demo@nexuslabs.io"
DEMO_PASSWORD = "NexusPlatform42"
SEED_DIR = ROOT / "benchmarks" / "datasets" / "seed"


async def seed(reset: bool) -> int:
    settings = Settings()
    if reset:
        for relative in ("data",):
            target = ROOT / relative
            if target.exists():
                shutil.rmtree(target)
                print(f"removed {target}")

    container = Container.build(settings)
    await container.startup()
    try:
        try:
            session = await container.identity.register(
                RegisterRequest(
                    email=DEMO_EMAIL,
                    password=DEMO_PASSWORD,
                    full_name="Demo Admin",
                    organization_name="Nexus Demo Org",
                    workspace_name="Demo Workspace",
                )
            )
            print(f"created demo account {DEMO_EMAIL}")
        except Exception as exc:
            print(f"demo account exists or could not be created ({type(exc).__name__}); "
                  "logging in instead")
            from nexus_contracts.auth import LoginRequest

            session = await container.identity.login(
                LoginRequest(email=DEMO_EMAIL, password=DEMO_PASSWORD)
            )

        tenant = TenantContext(
            user_id=session.user.id,
            email=session.user.email,
            organization_id=session.organization.id,
            workspace_id=session.workspace.id if session.workspace else None,
            role=session.membership.role,
        )

        for path in sorted(SEED_DIR.glob("*.txt")):
            data = path.read_bytes()
            result = await container.documents.upload(
                tenant,
                filename=path.name,
                content_type="text/plain",
                data=data,
            )
            print(
                f"uploaded {path.name}: duplicate={result.duplicate} "
                f"status={result.document.status.value} chunks={result.document.chunk_count}"
            )

        answer = await container.generation.ask(
            tenant,
            ChatQueryRequest(question="How long are customer documents retained?", top_k=4),
        )
        print("\nQ: How long are customer documents retained?")
        print(f"A: {answer.answer}")
        print(f"   grounded={answer.grounded} confidence={answer.confidence} "
              f"citations={len(answer.citations)}")
        for citation in answer.citations:
            print(f"   - {citation.document_title} p.{citation.page_number}: "
                  f"{citation.quote[:100]}")

        report = await container.evaluation.run(
            tenant, EvalRunRequest(dataset_name="nexus_demo", top_k=3)
        )
        print("\nevaluation (nexus_demo, k=3) — these are computed values:")
        for name, value in report.run.metrics.items():
            print(f"   {name}: {value}")

        print("\nAPI credentials:")
        print(f"   email:    {DEMO_EMAIL}")
        print(f"   password: {DEMO_PASSWORD}")
        print("   workspace:", tenant.workspace_id)
        return 0
    finally:
        await container.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed a NEXUS AI demo workspace")
    parser.add_argument("--reset", action="store_true", help="delete ./data first")
    args = parser.parse_args()
    return asyncio.run(seed(args.reset))


if __name__ == "__main__":
    raise SystemExit(main())
