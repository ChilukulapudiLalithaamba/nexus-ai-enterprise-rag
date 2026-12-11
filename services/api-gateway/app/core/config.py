"""Central application configuration.

Every value comes from the environment (or ``.env``). Validation happens once at
startup: an invalid configuration stops the process with a clear message instead
of failing on the first request.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from nexus_ai_core.config import model_spec
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_SECRET = "dev-only-insecure-secret-change-me-0123456789abcdef"
PROJECT_ROOT = Path(__file__).resolve().parents[3]
SUPPORTED_EMBEDDING_DIMENSIONS = 384


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # -------------------------------------------------------------- general
    app_name: str = "NEXUS AI"
    app_version: str = "0.1.0"
    environment: Literal["development", "test", "production"] = "development"
    debug: bool = False
    log_level: str = "INFO"
    log_json: bool = True
    docs_enabled: bool = True

    # ----------------------------------------------------------------- http
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    max_request_bytes: int = Field(default=64 * 1024 * 1024, ge=1024)
    request_timeout_seconds: float = Field(default=120.0, gt=0)
    rate_limit_enabled: bool = True
    rate_limit_requests_per_minute: int = Field(default=120, ge=1)
    trusted_hosts: str = "*"

    # ------------------------------------------------------------ security
    secret_key: SecretStr = SecretStr(DEV_SECRET)
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "nexus-ai"
    jwt_audience: str = "nexus-ai-api"
    access_token_ttl_minutes: int = Field(default=15, ge=1, le=1440)
    refresh_token_ttl_days: int = Field(default=7, ge=1, le=90)
    max_failed_logins: int = Field(default=5, ge=1, le=50)
    lockout_minutes: int = Field(default=15, ge=1, le=1440)

    # ------------------------------------------------------------ database
    database_url: str = "sqlite+aiosqlite:///./data/nexus.db"
    database_echo: bool = False
    database_pool_size: int = Field(default=5, ge=1, le=50)
    database_max_overflow: int = Field(default=10, ge=0, le=100)
    database_statement_timeout_ms: int = Field(default=15_000, ge=1000)
    auto_create_tables: bool = True

    # -------------------------------------------------------------- uploads
    storage_backend: Literal["local"] = "local"
    storage_path: str = "./data/documents"
    max_upload_bytes: int = Field(default=25 * 1024 * 1024, ge=1024)
    allowed_extensions: str = ".pdf,.docx,.txt,.md,.markdown,.csv,.html,.htm,.xlsx,.pptx,.json"

    # ---------------------------------------------------------- ingestion
    ingestion_run_mode: Literal["inline", "background"] = "inline"
    ingestion_max_attempts: int = Field(default=3, ge=1, le=10)
    chunk_size: int = Field(default=1000, ge=200, le=8000)
    chunk_overlap: int = Field(default=150, ge=0, le=4000)
    min_chunk_chars: int = Field(default=80, ge=0, le=2000)
    chunking_strategy: str = "sentence"
    chunk_max_chars: int = Field(default=8000, ge=200, le=16000)
    max_chunks_per_document: int = Field(default=5000, ge=1, le=100_000)
    parent_child_chunking: bool = False
    chunk_language: str | None = Field(default=None, max_length=16)
    duplicate_policy: Literal["reject", "reuse", "version"] = "reuse"
    ocr_enabled: bool = False
    ocr_language: str = "eng"

    # ----------------------------------------------------------- retrieval
    retrieval_top_k: int = Field(default=8, ge=1, le=50)
    retrieval_rrf_k: int = Field(default=60, ge=1, le=1000)
    retrieval_candidate_multiplier: int = Field(default=4, ge=1, le=20)
    retrieval_candidate_limit: int = Field(default=2000, ge=50, le=10_000)
    retrieval_dense_weight: float = Field(default=1.0, ge=0.0, le=10.0)
    retrieval_lexical_weight: float = Field(default=1.0, ge=0.0, le=10.0)
    retrieval_max_queries: int = Field(default=4, ge=1, le=8)
    retrieval_max_per_document: int = Field(default=2, ge=1, le=20)
    retrieval_max_parent_chars: int = Field(default=4000, ge=100, le=16_000)
    retrieval_expand_parents: bool = False
    retrieval_multi_query: bool = False
    retrieval_timeout_seconds: float = Field(default=10.0, gt=0.1, le=120.0)
    retrieval_min_score: float | None = Field(default=None, ge=0.0, le=1.0)
    rerank_enabled: bool = False
    reranker_mode: Literal["none", "lexical", "cross_encoder"] = "none"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    reranker_top_n: int = Field(default=20, ge=1, le=100)
    reranker_threshold: float | None = None
    reranker_device: str = "cpu"
    reranker_batch_size: int = Field(default=16, ge=1, le=128)
    reranker_max_candidates: int = Field(default=50, ge=1, le=200)
    max_context_tokens: int = Field(default=1800, ge=100, le=32000)

    # ---------------------------------------------------------------- AI
    llm_provider: Literal["extractive", "ollama", "openai_compatible"] = "extractive"
    llm_model: str = "extractive-baseline"
    llm_base_url: str | None = "http://localhost:11434"
    llm_api_key: SecretStr | None = None
    llm_temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    llm_max_tokens: int = Field(default=512, ge=1, le=8192)
    llm_timeout_seconds: float = Field(default=120.0, gt=0)
    llm_connect_timeout_seconds: float = Field(default=5.0, gt=0, le=60)
    llm_max_attempts: int = Field(default=2, ge=1, le=5)
    llm_retry_backoff_seconds: float = Field(default=0.5, ge=0.0, le=10.0)
    rag_history_messages: int = Field(default=6, ge=0, le=30)
    rag_history_chars: int = Field(default=800, ge=100, le=4000)
    rag_context_max_items: int = Field(default=6, ge=1, le=20)
    rag_context_max_per_document: int = Field(default=2, ge=1, le=10)
    rag_context_min_score: float = Field(default=0.0, ge=0.0, le=1.0)
    rag_conversation_ttl_days: int = Field(default=30, ge=0, le=365)

    # ---------------------------------------------------------------- agents
    agent_checkpoint_path: str = "./data/agent_checkpoints.sqlite"
    agent_max_steps: int = Field(default=12, ge=4, le=40)
    agent_max_iterations: int = Field(default=2, ge=1, le=5)
    agent_max_subtasks: int = Field(default=4, ge=1, le=8)
    agent_max_evidence: int = Field(default=8, ge=2, le=20)
    agent_execution_timeout_seconds: float = Field(default=180.0, gt=1, le=600)
    agent_approval_enabled: bool = True
    agent_approval_risk_levels: str = "high"
    agent_approval_action_types: str = ""       # empty means every action type
    agent_approval_expires_minutes: int = Field(default=1440, ge=5, le=10080)
    embedding_provider: Literal["hashing", "ollama", "sentence_transformers"] = "hashing"
    embedding_model: str = "hashing-lexical"
    embedding_dimensions: int = Field(default=SUPPORTED_EMBEDDING_DIMENSIONS, ge=1, le=4096)
    embedding_base_url: str | None = "http://localhost:11434"
    embedding_batch_size: int = Field(default=32, ge=1, le=256)
    embedding_max_attempts: int = Field(default=3, ge=1, le=10)
    embedding_index_on_ingest: bool = True
    embedding_index_type: Literal["hnsw", "ivfflat", "flat"] = "hnsw"
    retrieval_hnsw_ef_search: int = Field(default=40, ge=1, le=1000)
    embedding_index_hnsw_m: int = Field(default=16, ge=2, le=64)
    embedding_index_hnsw_ef_construction: int = Field(default=64, ge=4, le=512)
    embedding_index_ivfflat_lists: int = Field(default=100, ge=1, le=10_000)
    embedding_job_run_mode: Literal["inline", "background"] = "inline"
    embedding_job_max_attempts: int = Field(default=3, ge=1, le=10)
    embedding_worker_concurrency: int = Field(default=1, ge=1, le=8)
    orchestrator_prefer_langgraph: bool = False

    # ------------------------------------------------------------- audit
    audit_enabled: bool = True

    # ------------------------------------------------------- observability
    otel_enabled: bool = False
    otel_endpoint: str | None = None

    # ---------------------------------------------------------- evaluation
    datasets_dir: str = "benchmarks/datasets"

    # ---------------------------------------------------------- validators
    @field_validator("log_level")
    @classmethod
    def _valid_log_level(cls, value: str) -> str:
        allowed = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
        upper = value.upper()
        if upper not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {sorted(allowed)}")
        return upper

    @field_validator("cors_origins")
    @classmethod
    def _valid_cors(cls, value: str) -> str:
        for origin in value.split(","):
            origin = origin.strip()
            if not origin:
                continue
            if origin == "*":
                continue
            if not origin.startswith(("http://", "https://")):
                raise ValueError(f"CORS origin '{origin}' must start with http:// or https://")
        return value

    @field_validator("allowed_extensions")
    @classmethod
    def _valid_extensions(cls, value: str) -> str:
        extensions = [item.strip() for item in value.split(",") if item.strip()]
        if not extensions:
            raise ValueError("ALLOWED_EXTENSIONS must list at least one extension")
        for extension in extensions:
            if not extension.startswith("."):
                raise ValueError(f"Extension '{extension}' must start with a dot")
        return ",".join(extensions)

    @model_validator(mode="after")
    def _cross_field(self) -> Settings:
        if self.environment == "production" and self.secret_key.get_secret_value() == DEV_SECRET:
            raise ValueError(
                "SECRET_KEY must be set to a unique value of 32+ characters in production."
            )
        if len(self.secret_key.get_secret_value()) < 32:
            raise ValueError("SECRET_KEY must be at least 32 characters long.")
        if self.embedding_dimensions != SUPPORTED_EMBEDDING_DIMENSIONS:
            raise ValueError(
                "EMBEDDING_DIMENSIONS must be 384 in v1: the vector column is fixed by the "
                "database migration. Change the migration and re-index to use another size."
            )
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("CHUNK_OVERLAP must be smaller than CHUNK_SIZE.")
        if self.min_chunk_chars > self.chunk_size:
            raise ValueError("MIN_CHUNK_CHARS must not be larger than CHUNK_SIZE.")
        if self.chunk_max_chars < self.chunk_size:
            raise ValueError("CHUNK_MAX_CHARS must be at least CHUNK_SIZE.")
        if self.llm_provider == "openai_compatible" and not self.llm_base_url:
            raise ValueError("LLM_BASE_URL is required when LLM_PROVIDER=openai_compatible.")
        if self.embedding_provider in ("ollama",) and not self.embedding_base_url:
            raise ValueError("EMBEDDING_BASE_URL is required for the ollama embedding provider.")
        spec = model_spec(self.embedding_model)
        if spec is not None and spec.provider != self.embedding_provider:
            raise ValueError(
                f"EMBEDDING_MODEL '{self.embedding_model}' belongs to provider "
                f"'{spec.provider}', not '{self.embedding_provider}'."
            )
        if self.retrieval_dense_weight == 0 and self.retrieval_lexical_weight == 0:
            raise ValueError("At least one retrieval weight must be greater than zero.")
        allowed_risks = {"low", "medium", "high"}
        configured_risks = {
            item.strip() for item in self.agent_approval_risk_levels.split(",") if item.strip()
        }
        if configured_risks - allowed_risks:
            raise ValueError("AGENT_APPROVAL_RISK_LEVELS must contain low, medium or high.")
        return self

    # ------------------------------------------------------------ helpers
    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def trusted_host_list(self) -> list[str]:
        return [host.strip() for host in self.trusted_hosts.split(",") if host.strip()]

    @property
    def allowed_extension_list(self) -> tuple[str, ...]:
        return tuple(self.allowed_extensions.split(","))

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def resolved_storage_path(self) -> Path:
        path = Path(self.storage_path)
        return path if path.is_absolute() else (PROJECT_ROOT / path).resolve()

    @property
    def effective_reranker_mode(self) -> str:
        """RERANK_ENABLED is kept for older configs; the explicit mode wins."""
        if self.reranker_mode != "none":
            return self.reranker_mode
        return "lexical" if self.rerank_enabled else "none"

    def embedding_index_parameters(self) -> dict[str, int | str]:
        """Build parameters for the configured index type."""
        if self.embedding_index_type == "hnsw":
            return {
                "m": self.embedding_index_hnsw_m,
                "ef_construction": self.embedding_index_hnsw_ef_construction,
                "distance": "cosine",
            }
        if self.embedding_index_type == "ivfflat":
            return {"lists": self.embedding_index_ivfflat_lists, "distance": "cosine"}
        return {"distance": "cosine"}

    def llm_provider_kwargs(self) -> dict[str, str | float | None]:
        return {
            "base_url": self.llm_base_url,
            "api_key": self.llm_api_key.get_secret_value() if self.llm_api_key else None,
            "timeout_seconds": self.llm_timeout_seconds,
            "connect_timeout_seconds": self.llm_connect_timeout_seconds,
            "max_attempts": self.llm_max_attempts,
            "retry_backoff_seconds": self.llm_retry_backoff_seconds,
        }

    def safe_dict(self) -> dict[str, object]:
        """Settings safe to log or return (no secrets)."""
        return {
            "environment": self.environment,
            "app_version": self.app_version,
            "database_dialect": self.database_url.split(":", 1)[0],
            "llm_provider": self.llm_provider,
            "llm_model": self.llm_model,
            "embedding_provider": self.embedding_provider,
            "embedding_model": self.embedding_model,
            "embedding_dimensions": self.embedding_dimensions,
            "embedding_index_type": self.embedding_index_type,
            "ingestion_run_mode": self.ingestion_run_mode,
            "ocr_enabled": self.ocr_enabled,
            "rerank_enabled": self.rerank_enabled,
            "reranker_mode": self.reranker_mode,
            "retrieval_candidate_limit": self.retrieval_candidate_limit,
            "log_level": self.log_level,
            "otel_enabled": self.otel_enabled,
            "audit_enabled": self.audit_enabled,
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


__all__ = ["DEV_SECRET", "PROJECT_ROOT", "SUPPORTED_EMBEDDING_DIMENSIONS", "Settings", "get_settings"]
