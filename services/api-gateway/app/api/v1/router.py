"""API v1 router: assembles the versioned API surface."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    agents,
    audit,
    auth,
    chat,
    documents,
    embeddings,
    evaluation,
    feedback,
    health,
    ingestion,
    invitations,
    observability,
    organizations,
    retrieval,
    team,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(team.router)
api_router.include_router(organizations.router)
api_router.include_router(workspaces.router)
api_router.include_router(invitations.router)
api_router.include_router(documents.router)
api_router.include_router(ingestion.router)
api_router.include_router(embeddings.router)
api_router.include_router(retrieval.router)
api_router.include_router(retrieval.advanced_router)
api_router.include_router(chat.router)
api_router.include_router(evaluation.router, prefix="/evaluation")
api_router.include_router(evaluation.router, prefix="/evaluations")
api_router.include_router(audit.router)
api_router.include_router(feedback.router)
api_router.include_router(observability.router)
api_router.include_router(agents.router)
api_router.include_router(agents.approvals_router)

# Health endpoints also live under /api/v1 and at the root (below) so probes can
# use either path without a redirect.
api_router.include_router(health.router)

__all__ = ["api_router"]
