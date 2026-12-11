"""Grounded RAG endpoints (v1).

The original ``/chat/query`` path stays compatible. Streaming, verification and
full conversation management are added here, not in a second API surface.
"""

from __future__ import annotations

import json
from uuid import UUID

from fastapi import APIRouter, Depends, Path, Response
from fastapi.responses import StreamingResponse
from nexus_ai_core.exceptions import (
    ModelNotFoundError,
    ProviderTimeoutError,
    ProviderUnavailableError,
)
from nexus_common.responses import ApiResponse
from nexus_contracts.chat import (
    AnswerFeedback,
    ChatAnswer,
    ChatQueryRequest,
    ConversationCreate,
    ConversationDetail,
    ConversationRead,
    ConversationRename,
    MessageRead,
    VerifyRequest,
    VerifyResponse,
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


@router.post(
    "/stream",
    summary="Ask a question and stream retrieval, answer tokens and the final result",
    response_class=StreamingResponse,
)
async def stream(
    payload: ChatQueryRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> StreamingResponse:
    async def events():
        async for event in container.generation.stream(tenant, payload):
            data = json.dumps(event["data"], ensure_ascii=False)
            yield f"event: {event['event']}\ndata: {data}\n\n"

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/verify",
    response_model=ApiResponse[VerifyResponse],
    summary="Re-verify the citations of a stored assistant message",
)
async def verify(
    payload: VerifyRequest,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.generation.verify_message(tenant, payload.message_id))


@router.get(
    "/model",
    response_model=ApiResponse[dict],
    summary="Configured model, capabilities and availability (no secrets)",
)
async def model_status(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    provider = container.llm
    available = True
    models: list[str] = []
    notes: list[str] = []
    try:
        available = await provider.health()
        models = await provider.list_models()
    except (ProviderUnavailableError, ProviderTimeoutError, ModelNotFoundError):
        available = False
        notes.append("The provider is not reachable. Start it and pull the configured model.")
    payload = {
        "provider": provider.name,
        "model": provider.model,
        "available": available,
        "available_models": models,
        "local": not provider.is_remote,
        "capabilities": provider.capabilities(),
        "notes": notes,
    }
    return envelope(payload)


@router.get(
    "/conversations",
    response_model=ApiResponse[list[ConversationRead]],
    summary="Conversations owned by the caller in this workspace",
)
async def list_conversations(
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.generation.list_conversations(tenant))


@router.post(
    "/conversations",
    response_model=ApiResponse[ConversationRead],
    status_code=201,
    summary="Create an empty conversation",
)
async def create_conversation(
    payload: ConversationCreate | None = None,
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.generation.create_conversation(tenant, payload))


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


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=ApiResponse[list[MessageRead]],
    summary="Messages of one conversation",
)
async def list_messages(
    conversation_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(await container.generation.list_messages(tenant, conversation_id))


@router.patch(
    "/conversations/{conversation_id}",
    response_model=ApiResponse[ConversationRead],
    summary="Rename a conversation",
)
async def rename_conversation(
    payload: ConversationRename,
    conversation_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> dict:
    return envelope(
        await container.generation.rename_conversation(tenant, conversation_id, payload)
    )


@router.delete(
    "/conversations/{conversation_id}",
    status_code=204,
    summary="Delete a conversation and its messages",
)
async def delete_conversation(
    conversation_id: UUID = Path(),
    container: Container = Depends(get_container),
    tenant: TenantContext = Depends(get_tenant),
) -> Response:
    await container.generation.delete_conversation(tenant, conversation_id)
    return Response(status_code=204)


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
