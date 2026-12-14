"""Seed a development demo organization and index the sample corpus.

This is a real end-to-end run: it creates (or reuses) a demo account, uploads
the seed files through the document service, asks a real question and runs a
real evaluation. It prints the metrics that were actually computed.

Credentials are generated with :mod:`secrets`, hashed by the identity service
(Argon2id) before storage, and written once to ``.local-demo-credentials.txt``
in the repository root. That file is Git-ignored. The seeder refuses to run in
production.

Usage::

    python scripts/seed_demo.py                 # create or reuse the demo account
    python scripts/seed_demo.py --rotate-password
    python scripts/seed_demo.py --reset         # delete ./data first (local only)
    python scripts/seed_demo.py --email me@example.com --password '...'
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import secrets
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
    "services/embedding-service",
    "services/retrieval-service",
    "services/ai-orchestrator",
    "services/generation-service",
    "services/evaluation-service",
    "services/audit-service",
    "services/agent-service",
):
    path = str(ROOT / relative)
    if path not in sys.path:
        sys.path.insert(0, path)

from app.core.config import Settings  # noqa: E402
from app.core.container import Container  # noqa: E402
from nexus_contracts.auth import LoginRequest  # noqa: E402
from nexus_contracts.chat import ChatQueryRequest  # noqa: E402
from nexus_contracts.evaluation import EvalRunRequest  # noqa: E402
from nexus_security.tenant import TenantContext  # noqa: E402

DEFAULT_EMAIL = "demo@nexuslabs.io"
CREDENTIALS_FILE = ROOT / ".local-demo-credentials.txt"
SEED_DIR = ROOT / "benchmarks" / "datasets" / "seed"


def _refuse_production(settings: Settings) -> None:
    if settings.environment.lower() == "production":
        raise SystemExit(
            "Refusing to seed demo data in production. "
            "Set ENVIRONMENT=development (or test) to use this script."
        )


def _write_credentials(email: str, password: str, workspace_id: object, role: str) -> None:
    CREDENTIALS_FILE.write_text(
        "# Local development demo credentials. Do not commit this file.\n"
        f"email={email}\n"
        f"password={password}\n"
        f"workspace_id={workspace_id}\n"
        f"role={role}\n"
        "# Reset: python scripts/seed_demo.py --rotate-password\n",
        encoding="utf-8",
    )
    # Windows may not support POSIX modes; the file is still Git-ignored.
    with contextlib.suppress(OSError):
        CREDENTIALS_FILE.chmod(0o600)
    print(f"credentials written to {CREDENTIALS_FILE} (Git-ignored)")


async def _ensure_account(container: Container, email: str, password: str, rotate: bool):
    from nexus_contracts.auth import RegisterRequest as _Register

    existing = None
    try:
        existing = await container.identity.login(LoginRequest(email=email, password=password))
    except Exception:
        existing = None

    if existing is not None:
        print(f"demo account {email} already exists; credentials are unchanged")
        return existing

    if rotate:
        try:
            token = await container.identity.forgot_password(email)
        except Exception as exc:
            raise SystemExit(
                f"Could not rotate the password for {email} ({type(exc).__name__}). "
                "Use --reset on a local database, or delete the account first."
            ) from exc
        if not token:
            raise SystemExit("This deployment does not return reset tokens; cannot rotate.")
        await container.identity.reset_password(token, password)
        print(f"demo account {email} password rotated")
        return await container.identity.login(LoginRequest(email=email, password=password))

    try:
        session = await container.identity.register(
            _Register(
                email=email,
                password=password,
                full_name="Demo Admin",
                organization_name="Nexus Demo Org",
                workspace_name="Demo Workspace",
            )
        )
        print(f"created demo account {email}")
        return session
    except Exception as exc:
        raise SystemExit(
            f"Could not create {email} ({type(exc).__name__}). "
            "The account may exist with another password. Use --rotate-password."
        ) from exc


async def seed(args: argparse.Namespace) -> int:
    settings = Settings()
    _refuse_production(settings)

    if args.reset:
        target = ROOT / "data"
        if target.exists():
            shutil.rmtree(target)
            print(f"removed {target}")

    password = args.password or secrets.token_urlsafe(18)
    container = Container.build(settings)
    await container.startup()
    try:
        session = await _ensure_account(container, args.email, password, args.rotate_password)
        tenant = TenantContext(
            user_id=session.user.id,
            email=session.user.email,
            organization_id=session.organization.id,
            workspace_id=session.workspace.id if session.workspace else None,
            role=session.membership.role,
        )

        for path in sorted(SEED_DIR.glob("*")):
            if not path.is_file():
                continue
            result = await container.documents.upload(
                tenant,
                filename=path.name,
                content_type="text/plain",
                data=path.read_bytes(),
            )
            print(
                f"uploaded {path.name}: duplicate={result.duplicate} "
                f"status={result.document.status.value} chunks={result.document.chunk_count}"
            )

        answer = await container.generation.ask(
            tenant,
            ChatQueryRequest(
                question="How long are customer documents retained?", top_k=4
            ),
        )
        print("\nQ: How long are customer documents retained?")
        print(f"A: {answer.answer}")
        print(
            f"   grounded={answer.grounded} confidence={answer.confidence} "
            f"citations={len(answer.citations)}"
        )
        for citation in answer.citations:
            print(
                f"   - {citation.document_title} p.{citation.page_number}: "
                f"{citation.quote[:100]}"
            )

        report = await container.evaluation.run(
            tenant, EvalRunRequest(dataset_name="nexus_demo", top_k=3)
        )
        print("\nevaluation (nexus_demo, k=3) - computed values:")
        for name, value in report.run.metrics.items():
            print(f"   {name}: {value}")

        _write_credentials(
            session.user.email, password, tenant.workspace_id, tenant.role.value
        )
        return 0
    finally:
        await container.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed a local NEXUS AI demo workspace")
    parser.add_argument("--email", default=DEFAULT_EMAIL, help="demo account email")
    parser.add_argument(
        "--password",
        default=None,
        help="password to use; generated with secrets.token_urlsafe(18) when omitted",
    )
    parser.add_argument("--reset", action="store_true", help="delete ./data first (local only)")
    parser.add_argument(
        "--rotate-password",
        action="store_true",
        help="reset the password of an existing demo account (development only)",
    )
    return asyncio.run(seed(parser.parse_args()))


if __name__ == "__main__":
    raise SystemExit(main())
