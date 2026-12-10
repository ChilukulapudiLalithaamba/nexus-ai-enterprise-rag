"""Application container: builds and holds every service instance.

Explicit constructor wiring (no hidden globals) keeps the dependency graph
readable and makes tests able to build a container with a temporary database and
in-memory storage.
"""

from __future__ import annotations

from dataclasses import dataclass

from audit_service.application.service import AuditQueryService, SqlAuditWriter
from document_service.application.service import DocumentService
from document_service.application.validation import UploadValidator
from document_service.infrastructure.storage import LocalFileStorage, StorageBackend
from evaluation_service.application.service import EvaluationService
from generation_service.application.service import GenerationService
from identity_service.application.service import IdentityService
from ingestion_service.application.chunking import ChunkingConfig
from ingestion_service.application.pipeline import IngestionPipeline
from ingestion_service.application.service import IngestionService
from ingestion_service.infrastructure.extractors import NullOcrEngine, TesseractOcrEngine
from nexus_ai_core.config import EmbeddingConfig, LLMConfig
from nexus_ai_core.embeddings.base import EmbeddingProvider
from nexus_ai_core.providers.base import LLMProvider
from nexus_ai_core.registry import build_embedding_provider, build_llm_provider
from nexus_common.audit import AuditWriter
from nexus_common.db.session import Database
from nexus_contracts.chat import ChatQueryRequest
from nexus_observability.logging import configure_logging, get_logger
from nexus_observability.metrics import Metrics, NoOpMetrics, PrometheusMetrics
from nexus_observability.tracing import Tracer, build_tracer
from nexus_security.jwt import JwtService
from nexus_security.tenant import TenantContext
from retrieval_service.application.reranking import LexicalReranker, NoOpReranker
from retrieval_service.application.service import RetrievalService

from app.core import models as _models  # noqa: F401 - registers all tables
from app.core.config import Settings

logger = get_logger(__name__)


@dataclass
class Container:
    settings: Settings
    database: Database
    storage: StorageBackend
    jwt: JwtService
    llm: LLMProvider
    embeddings: EmbeddingProvider
    audit_writer: AuditWriter
    identity: IdentityService
    documents: DocumentService
    ingestion: IngestionService
    retrieval: RetrievalService
    generation: GenerationService
    evaluation: EvaluationService
    audit_query: AuditQueryService
    metrics: Metrics
    tracer: Tracer

    @classmethod
    def build(
        cls,
        settings: Settings | None = None,
        *,
        database: Database | None = None,
        storage: StorageBackend | None = None,
        audit_writer: AuditWriter | None = None,
        metrics: Metrics | None = None,
    ) -> Container:
        settings = settings or Settings()
        configure_logging(
            level=settings.log_level,
            service_name="nexus-api-gateway",
            environment=settings.environment,
            json_logs=settings.log_json,
        )

        db = database or Database(
            settings.database_url,
            echo=settings.database_echo,
            pool_size=settings.database_pool_size,
            max_overflow=settings.database_max_overflow,
            statement_timeout_ms=settings.database_statement_timeout_ms,
        )
        store = storage or LocalFileStorage(settings.resolved_storage_path())

        jwt = JwtService(
            settings.secret_key.get_secret_value(),
            algorithm=settings.jwt_algorithm,
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            access_ttl_minutes=settings.access_token_ttl_minutes,
            refresh_ttl_days=settings.refresh_token_ttl_days,
        )

        llm = build_llm_provider(
            LLMConfig(
                provider=settings.llm_provider,
                model=settings.llm_model,
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_tokens,
                base_url=settings.llm_base_url,
                api_key=settings.llm_api_key.get_secret_value()
                if settings.llm_api_key
                else None,
                timeout_seconds=settings.llm_timeout_seconds,
            )
        )
        embeddings = build_embedding_provider(
            EmbeddingConfig(
                provider=settings.embedding_provider,
                model=settings.embedding_model,
                dimensions=settings.embedding_dimensions,
                base_url=settings.embedding_base_url,
                timeout_seconds=settings.llm_timeout_seconds,
            )
        )

        audit = audit_writer or SqlAuditWriter(db, enabled=settings.audit_enabled)

        identity = IdentityService(
            db,
            jwt,
            audit=audit,
            max_failed_logins=settings.max_failed_logins,
            lockout_minutes=settings.lockout_minutes,
            environment=settings.environment,
        )

        ocr = TesseractOcrEngine(settings.ocr_language) if settings.ocr_enabled else NullOcrEngine()
        chunking = ChunkingConfig(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            min_chunk_chars=settings.min_chunk_chars,
        )
        pipeline = IngestionPipeline(
            db, store, embeddings, chunking=chunking, ocr=ocr, audit=audit
        )
        ingestion = IngestionService(
            db,
            pipeline,
            max_attempts=settings.ingestion_max_attempts,
            run_mode=settings.ingestion_run_mode,
            audit=audit,
        )

        documents = DocumentService(
            db,
            store,
            UploadValidator(
                max_bytes=settings.max_upload_bytes,
                allowed_extensions=settings.allowed_extension_list,
            ),
            ingestion=ingestion,
            audit=audit,
        )

        retrieval = RetrievalService(
            db,
            embeddings,
            rrf_k=settings.retrieval_rrf_k,
            candidate_multiplier=settings.retrieval_candidate_multiplier,
            reranker=LexicalReranker() if settings.rerank_enabled else NoOpReranker(),
        )

        generation = GenerationService(
            db,
            retrieval,
            llm,
            temperature=settings.llm_temperature,
            max_answer_tokens=settings.llm_max_tokens,
            audit=audit,
        )

        async def evaluate_answer(
            tenant: TenantContext, question: str
        ) -> tuple[str, list[str]]:
            answer = await generation.ask(
                tenant,
                ChatQueryRequest(
                    question=question,
                    top_k=settings.retrieval_top_k,
                    use_history=False,
                ),
            )
            return answer.answer, [citation.quote for citation in answer.citations]

        evaluation = EvaluationService(
            db,
            retrieval,
            datasets_dir=settings.datasets_dir,
            answer_fn=evaluate_answer if settings.llm_provider != "extractive" else None,
        )

        if metrics is None:
            if settings.environment == "test":
                metrics = NoOpMetrics()
            else:
                try:
                    metrics = PrometheusMetrics()
                except RuntimeError:  # pragma: no cover - prometheus optional
                    metrics = NoOpMetrics()

        tracer = build_tracer(
            service_name="nexus-api-gateway",
            enabled=settings.otel_enabled,
            endpoint=settings.otel_endpoint,
        )

        logger.info("container initialised", extra={"components": settings.safe_dict()})
        return cls(
            settings=settings,
            database=db,
            storage=store,
            jwt=jwt,
            llm=llm,
            embeddings=embeddings,
            audit_writer=audit,
            identity=identity,
            documents=documents,
            ingestion=ingestion,
            retrieval=retrieval,
            generation=generation,
            evaluation=evaluation,
            audit_query=AuditQueryService(db),
            metrics=metrics,
            tracer=tracer,
        )

    async def startup(self) -> None:
        if self.settings.auto_create_tables:
            await self.database.create_all()
            async with self.database.transaction() as session:
                from identity_service.infrastructure.seed import seed_rbac_catalog

                await seed_rbac_catalog(session)
            logger.warning(
                "tables created with create_all (development only). "
                "Use Alembic migrations for production."
            )
        health = await self.database.health_check()
        if health.healthy:
            logger.info("database reachable", extra={"latency_ms": health.latency_ms})
        else:
            logger.error("database unreachable at startup", extra={"error": health.error})

    async def shutdown(self) -> None:
        await self.ingestion.shutdown()
        await self.database.dispose()
        logger.info("container shut down")

    def safe_snapshot(self) -> dict[str, object]:
        return {
            **self.settings.safe_dict(),
            "ingestion_runner": self.ingestion.runner_mode,
            "retrieval_backend": self.retrieval.backend,
            "llm_provider": self.llm.name,
            "llm_model": self.llm.model,
            "embedding_provider": self.embeddings.name,
            "embedding_dimensions": self.embeddings.dimensions,
        }


__all__ = ["Container"]
