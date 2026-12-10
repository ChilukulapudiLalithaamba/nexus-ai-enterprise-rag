"""Versioned request/response contracts shared by the API gateway and services."""

from nexus_contracts.audit import AuditEventRead, AuditQuery
from nexus_contracts.auth import (
    ChangePasswordRequest,
    LoginRequest,
    LogoutRequest,
    MemberRead,
    MembershipRead,
    MeResponse,
    OrganizationRead,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    TokenPair,
    UserRead,
    WorkspaceRead,
)
from nexus_contracts.chat import (
    AnswerFeedback,
    ChatAnswer,
    ChatQueryRequest,
    Citation,
    ConversationDetail,
    ConversationRead,
    MessageRead,
)
from nexus_contracts.documents import (
    ChunkRead,
    DocumentDetail,
    DocumentRead,
    DocumentVersionRead,
    UploadAccepted,
)
from nexus_contracts.evaluation import (
    EvalCase,
    EvalDataset,
    EvalReport,
    EvalRunRead,
    EvalRunRequest,
    MetricResult,
)
from nexus_contracts.events import DomainEvent
from nexus_contracts.ingestion import IngestionJobRead, IngestionTriggerResponse
from nexus_contracts.retrieval import (
    IndexStatus,
    RetrievalFilters,
    RetrievedChunk,
    SearchRequest,
    SearchResponse,
)

CONTRACT_VERSION = "v1"

__all__ = [
    "CONTRACT_VERSION",
    "AnswerFeedback",
    "AuditEventRead",
    "AuditQuery",
    "ChangePasswordRequest",
    "ChatAnswer",
    "ChatQueryRequest",
    "ChunkRead",
    "Citation",
    "ConversationDetail",
    "ConversationRead",
    "DocumentDetail",
    "DocumentRead",
    "DocumentVersionRead",
    "DomainEvent",
    "EvalCase",
    "EvalDataset",
    "EvalReport",
    "EvalRunRead",
    "EvalRunRequest",
    "IndexStatus",
    "IngestionJobRead",
    "IngestionTriggerResponse",
    "LoginRequest",
    "LogoutRequest",
    "MeResponse",
    "MemberRead",
    "MembershipRead",
    "MessageRead",
    "MetricResult",
    "OrganizationRead",
    "RefreshRequest",
    "RegisterRequest",
    "RegisterResponse",
    "RetrievalFilters",
    "RetrievedChunk",
    "SearchRequest",
    "SearchResponse",
    "TokenPair",
    "UploadAccepted",
    "UserRead",
    "WorkspaceRead",
]
