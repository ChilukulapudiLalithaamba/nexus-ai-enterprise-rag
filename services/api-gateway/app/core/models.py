"""Model registry.

Importing this module loads every SQLAlchemy model into ``Base.metadata``. Both
Alembic and the development ``create_all`` path import it, so no table can be
silently left out of a migration.
"""

from __future__ import annotations

from agent_service.infrastructure.models import (
    AGENT_TABLES,
    AgentApproval,
    AgentApprovalPolicy,
    AgentExecution,
    AgentTraceStep,
)
from audit_service.infrastructure.models import AUDIT_TABLES, AuditEvent
from document_service.infrastructure.models import (
    DOCUMENT_TABLES,
    Document,
    DocumentChunk,
    DocumentVersion,
)
from embedding_service.infrastructure.models import (
    EMBEDDING_TABLES,
    ChunkEmbedding,
    EmbeddingIndex,
    EmbeddingJob,
)
from evaluation_service.infrastructure.models import EVALUATION_TABLES, EvaluationRun
from generation_service.infrastructure.models import (
    GENERATION_TABLES,
    Conversation,
    Message,
)
from identity_service.infrastructure.models import (
    IDENTITY_TABLES,
    Invitation,
    Membership,
    Organization,
    PasswordResetToken,
    PermissionRecord,
    RefreshToken,
    RolePermission,
    RoleRecord,
    User,
    Workspace,
)
from ingestion_service.infrastructure.models import INGESTION_TABLES, IngestionJob
from nexus_common.db.base import Base
from retrieval_service.infrastructure.models import (
    RETRIEVAL_TABLES,
    RetrievalEvent,
    RetrievalFeedback,
)

from app.infrastructure.feedback import FEEDBACK_TABLES, AnswerFeedback
from app.infrastructure.observability import (
    OBSERVABILITY_TABLES,
    ObservabilityAlert,
    ObservabilityError,
    ObservabilityMetricEvent,
    ObservabilitySpan,
    ObservabilityTrace,
)

ALL_TABLES: tuple[str, ...] = (
    *IDENTITY_TABLES,
    *DOCUMENT_TABLES,
    *INGESTION_TABLES,
    *EMBEDDING_TABLES,
    *GENERATION_TABLES,
    *AUDIT_TABLES,
    *EVALUATION_TABLES,
    *RETRIEVAL_TABLES,
    *AGENT_TABLES,
    *FEEDBACK_TABLES,
    *OBSERVABILITY_TABLES,
)

_SERVICE_MODELS = (
    Organization,
    User,
    Workspace,
    Invitation,
    Membership,
    PasswordResetToken,
    PermissionRecord,
    RefreshToken,
    RolePermission,
    RoleRecord,
    Document,
    DocumentVersion,
    DocumentChunk,
    IngestionJob,
    ChunkEmbedding,
    EmbeddingIndex,
    EmbeddingJob,
    Conversation,
    Message,
    AuditEvent,
    EvaluationRun,
    RetrievalEvent,
    RetrievalFeedback,
    AgentExecution,
    AgentApproval,
    AgentTraceStep,
    AgentApprovalPolicy,
    AnswerFeedback,
    ObservabilityAlert,
    ObservabilityError,
    ObservabilityMetricEvent,
    ObservabilitySpan,
    ObservabilityTrace,
)


def register_models() -> type[Base]:
    """Return the declarative base after importing all models."""
    assert all(
        model.__tablename__ in Base.metadata.tables for model in _SERVICE_MODELS
    ), "a model is missing from Base.metadata"
    return Base


__all__ = ["ALL_TABLES", "Base", "register_models"]
