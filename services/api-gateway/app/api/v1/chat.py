"""Conversational RAG endpoints (v1)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Path
from nexus_common.responses import ApiResponse
from nexus_contracts.chat import (
    AnswerFeedback,
    ChatAnswer,
    ChatQueryRequest,
    ConversationDetail,
    ConversationRead,
)
from nexus_security.tenant import TenantContext

from app.core.container import Container
from app.core.deps import ClientMeta, get_client_meta, get_container, get_tenant
from app.core.errors import envelope

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post(
    "/query",
    response_model=ApiResponse[ChatAnswer],
    summary="Ask a question and get a citation-grounded answer",
)
async def query(
    payload: ChatQueryRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.generation.ask(tenant, payload))


@router.get(
    "/conversations",
    response_model=ApiResponse[list[ConversationRead]],
    summary="Recent conversations in this workspace",
)
async def list_conversations(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.generation.list_conversations(tenant))


@router.get(
    "/conversations/{conversation_id}",
    response_model=ApiResponse[ConversationDetail],
    summary="Conversation with messages and citations",
)
async def get_conversation(
    conversation_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.generation.get_conversation(tenant, conversation_id))


@router.post(
    "/messages/{message_id}/feedback",
    response_model=ApiResponse[dict],
    summary="Record helpful / not helpful feedback on an answer",
)
async def feedback(
    payload: AnswerFeedback,
    message_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
    client: ClientMeta = Depends(get_client_meta),
) -> dict:
    # Feedback is stored as an audit event: append-only, queryable, and free of
    # a dedicated table that would need its own retention policy.
    await container.audit_writer.write(
        action="chat.feedback",
        resource_type="message",
        resource_id=str(message_id),
        organization_id=tenant.organization_id,
        workspace_id=tenant.workspace_id,
        actor_id=tenant.user_id,
        actor_email=tenant.email,
        ip_address=client.ip_address,
        detail={"rating": payload.rating, "comment": (payload.comment or "")[:500]},
    )
    return envelope({"recorded": True})
