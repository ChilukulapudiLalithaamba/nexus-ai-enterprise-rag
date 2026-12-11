"""Domain vocabulary shared by services and API contracts.

These enums are part of the shared kernel: the HTTP contract, the authorization
rules and the database rows must agree on the exact same values.
"""

from __future__ import annotations

from enum import StrEnum


class Role(StrEnum):
    """Roles, ordered from most to least privileged."""

    SUPER_ADMIN = "super_admin"
    ORG_ADMIN = "org_admin"
    WORKSPACE_ADMIN = "workspace_admin"
    MEMBER = "member"
    VIEWER = "viewer"

    @property
    def rank(self) -> int:
        """Higher rank means more privilege."""
        return {
            Role.SUPER_ADMIN: 50,
            Role.ORG_ADMIN: 40,
            Role.WORKSPACE_ADMIN: 30,
            Role.MEMBER: 20,
            Role.VIEWER: 10,
        }[self]

    @property
    def label(self) -> str:
        return self.value.replace("_", " ").title()


class Permission(StrEnum):
    """Fine-grained capabilities checked by the services."""

    # Organization
    ORG_READ = "org:read"
    ORG_UPDATE = "org:update"
    ORG_MANAGE_MEMBERS = "org:manage_members"
    # Workspace
    WORKSPACE_CREATE = "workspace:create"
    WORKSPACE_READ = "workspace:read"
    WORKSPACE_UPDATE = "workspace:update"
    WORKSPACE_DELETE = "workspace:delete"
    # Documents
    DOCUMENT_READ = "document:read"
    DOCUMENT_CREATE = "document:create"
    DOCUMENT_DELETE = "document:delete"
    DOCUMENT_INGEST = "document:ingest"
    # Retrieval / chat
    SEARCH_EXECUTE = "search:execute"
    CHAT_EXECUTE = "chat:execute"
    CHAT_READ = "chat:read"
    # Evaluation / audit
    EVALUATION_READ = "evaluation:read"
    EVALUATION_RUN = "evaluation:run"
    AUDIT_READ = "audit:read"
    # Agents and human approvals
    AGENT_RUN = "agent:run"
    AGENT_READ = "agent:read"
    APPROVAL_DECIDE = "approval:decide"
    # System
    SYSTEM_ADMIN = "system:admin"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    QUEUED = "queued"
    VALIDATING = "validating"
    EXTRACTING = "extracting"
    EXTRACTED = "extracted"
    FAILED = "failed"
    CANCELLED = "cancelled"
    ARCHIVED = "archived"
    # Backwards-compatible aliases for the v1 ingestion vocabulary.
    PROCESSING = "processing"
    INDEXED = "indexed"


class IngestionState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"

    @property
    def is_terminal(self) -> bool:
        return self in (IngestionState.SUCCEEDED, IngestionState.FAILED)

    @property
    def is_retryable(self) -> bool:
        return self is IngestionState.FAILED


class EmbeddingIndexStatus(StrEnum):
    """Lifecycle of one workspace vector index."""

    EMPTY = "empty"
    BUILDING = "building"
    READY = "ready"
    STALE = "stale"
    FAILED = "failed"


class EmbeddingJobKind(StrEnum):
    """What an embedding job operates on."""

    DOCUMENT = "document"
    WORKSPACE = "workspace"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class RetrievalRating(StrEnum):
    """Human judgement of one retrieved chunk."""

    RELEVANT = "relevant"
    PARTIALLY_RELEVANT = "partially_relevant"
    NOT_RELEVANT = "not_relevant"


class EvaluationStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class InvitationStatus(StrEnum):
    """Lifecycle of an organization/workspace invitation."""

    PENDING = "pending"
    ACCEPTED = "accepted"
    REVOKED = "revoked"
    EXPIRED = "expired"


ALL_ROLES: tuple[Role, ...] = tuple(Role)
