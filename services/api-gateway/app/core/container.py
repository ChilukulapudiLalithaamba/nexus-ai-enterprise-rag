"""Application container: builds and holds every service instance.

Explicit constructor wiring (no hidden globals) keeps the dependency graph
readable and makes tests able to build a container with a temporary database and
in-memory storage.
"""

from __future__ import annotations

from dataclasses import dataclass

from agent_service.application.service import AgentResearchService, AgentSettings
from ai_orchestrator.application.context import ContextAssembler
from audit_service.application.service import AuditQueryService, SqlAuditWriter
from document_service.application.service import DocumentService
from document_service.application.validation import UploadValidator
from document_service.infrastructure.storage import LocalFileStorage, StorageBackend
from embedding_service.application.indexer import EmbeddingIndexer
from embedding_service.application.jobs import EmbeddingJobService
from embedding_service.application.service import EmbeddingService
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
from retrieval_service.application.quality import RetrievalQualityService
from retrieval_service.application.reranking import build_reranker
from retrieval_service.application.service import RetrievalService

from app.application.feedback import FeedbackService
from app.application.observability import ObservabilityService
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
    embedding_indexer: EmbeddingIndexer
    embedding_jobs: EmbeddingJobService
    embedding_index: EmbeddingService
    audit_writer: AuditWriter
    identity: IdentityService
    documents: DocumentService
    ingestion: IngestionService
    retrieval: RetrievalService
    generation: GenerationService
    evaluation: EvaluationService
    agents: AgentResearchService
    feedback: FeedbackService
    observability: ObservabilityService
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

        if metrics is None:
            if settings.environment == "test":
                metrics = NoOpMetrics()
            else:
                try:
                    metrics = PrometheusMetrics()
                except RuntimeError:  # pragma: no cover - prometheus optional
                    metrics = NoOpMetrics()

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
                connect_timeout_seconds=settings.llm_connect_timeout_seconds,
                max_attempts=settings.llm_max_attempts,
                retry_backoff_seconds=settings.llm_retry_backoff_seconds,
            )
        )
        embeddings = build_embedding_provider(
            EmbeddingConfig(
                provider=settings.embedding_provider,
                model=settings.embedding_model,
                dimensions=settings.embedding_dimensions,
                base_url=settings.embedding_base_url,
                timeout_seconds=settings.llm_timeout_seconds,
                batch_size=settings.embedding_batch_size,
                max_attempts=settings.embedding_max_attempts,
            )
        )
        indexer = EmbeddingIndexer(
            db,
            embeddings,
            batch_size=settings.embedding_batch_size,
            max_attempts=settings.embedding_max_attempts,
            index_type=settings.embedding_index_type,
            index_parameters=settings.embedding_index_parameters(),
            metrics=metrics,
        )
        embedding_jobs = EmbeddingJobService(
            db,
            indexer,
            run_mode=settings.embedding_job_run_mode,
            max_attempts=settings.embedding_job_max_attempts,
            concurrency=settings.embedding_worker_concurrency,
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
            max_chunk_chars=settings.chunk_max_chars,
            max_chunks_per_document=settings.max_chunks_per_document,
            strategy=settings.chunking_strategy,
            language=settings.chunk_language,
            parent_child=settings.parent_child_chunking,
        )
        pipeline = IngestionPipeline(
            db,
            store,
            embeddings,
            chunking=chunking,
            ocr=ocr,
            audit=audit,
            indexer=indexer if settings.embedding_index_on_ingest else None,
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
            duplicate_policy=settings.duplicate_policy,
        )

        reranker = build_reranker(
            settings.effective_reranker_mode,
            model=settings.reranker_model,
            threshold=settings.reranker_threshold,
            device=settings.reranker_device,
            batch_size=settings.reranker_batch_size,
            max_candidates=settings.reranker_max_candidates,
        )
        retrieval_quality = RetrievalQualityService(db, metrics=metrics)
        retrieval = RetrievalService(
            db,
            embeddings,
            rrf_k=settings.retrieval_rrf_k,
            candidate_multiplier=settings.retrieval_candidate_multiplier,
            reranker=reranker,
            dense_weight=settings.retrieval_dense_weight,
            lexical_weight=settings.retrieval_lexical_weight,
            candidate_limit=settings.retrieval_candidate_limit,
            max_queries=settings.retrieval_max_queries,
            max_per_document=settings.retrieval_max_per_document,
            max_parent_chars=settings.retrieval_max_parent_chars,
            rerank_top_n=settings.reranker_top_n,
            metrics=metrics,
            quality=retrieval_quality,
            search_timeout_seconds=settings.retrieval_timeout_seconds,
            hnsw_ef_search=settings.retrieval_hnsw_ef_search,
        )

        generation = GenerationService(
            db,
            retrieval,
            llm,
            assembler=ContextAssembler(
                max_context_tokens=settings.max_context_tokens,
                max_items=settings.rag_context_max_items,
                max_per_document=settings.rag_context_max_per_document,
                min_score=settings.rag_context_min_score,
            ),
            temperature=settings.llm_temperature,
            max_answer_tokens=settings.llm_max_tokens,
            history_messages=settings.rag_history_messages,
            history_chars=settings.rag_history_chars,
            conversation_ttl_days=settings.rag_conversation_ttl_days,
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

        embedding_index = EmbeddingService(db, indexer, embedding_jobs, audit=audit)

        evaluation = EvaluationService(
            db,
            retrieval,
            datasets_dir=settings.datasets_dir,
            answer_fn=evaluate_answer if settings.llm_provider != "extractive" else None,
        )

        agents = AgentResearchService(
            db,
            retrieval,
            llm,
            settings=AgentSettings(
                checkpoint_path=settings.agent_checkpoint_path,
                max_steps=settings.agent_max_steps,
                max_iterations=settings.agent_max_iterations,
                max_subtasks=settings.agent_max_subtasks,
                max_evidence=settings.agent_max_evidence,
                approval_enabled=settings.agent_approval_enabled,
                approval_risk_levels=tuple(
                    item.strip()
                    for item in settings.agent_approval_risk_levels.split(",")
                    if item.strip()
                ),
                approval_action_types=tuple(
                    item.strip()
                    for item in settings.agent_approval_action_types.split(",")
                    if item.strip()
                ),
                approval_expires_minutes=settings.agent_approval_expires_minutes,
                execution_timeout_seconds=settings.agent_execution_timeout_seconds,
            ),
            audit=audit,
        )

        evaluation._agents = agents
        evaluation._agents = agents
        feedback = FeedbackService(db)
        observability = ObservabilityService(db)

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
            embedding_indexer=indexer,
            embedding_jobs=embedding_jobs,
            embedding_index=embedding_index,
            audit_writer=audit,
            identity=identity,
            documents=documents,
            ingestion=ingestion,
            retrieval=retrieval,
            generation=generation,
            evaluation=evaluation,
            agents=agents,
            feedback=feedback,
            observability=observability,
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
        await self.embedding_jobs.shutdown()
        await self.database.dispose()
        logger.info("container shut down")

    def safe_snapshot(self) -> dict[str, object]:
        return {
            **self.settings.safe_dict(),
            "ingestion_runner": self.ingestion.runner_mode,
            "embedding_job_runner": self.embedding_jobs.runner_mode,
            "embedding_index_type": self.embedding_indexer.index_type,
            "retrieval_backend": self.retrieval.backend,
            "llm_provider": self.llm.name,
            "llm_model": self.llm.model,
            "embedding_provider": self.embeddings.name,
            "embedding_dimensions": self.embeddings.dimensions,
        }


__all__ = ["Container"]
