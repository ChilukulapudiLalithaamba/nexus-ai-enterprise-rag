"""Evaluation service: run retrieval metrics over a labelled dataset.

Only retrieval metrics run without extra dependencies. Answer-quality metrics
need an ``answer_fn`` (wired to the generation service); otherwise they are
reported as ``not_run`` instead of being invented.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from uuid import UUID

from nexus_common.db.session import Database
from nexus_common.enums import EvaluationStatus, Permission
from nexus_common.exceptions import ConflictError
from nexus_common.pagination import Page, PageParams
from nexus_common.time import utcnow
from nexus_contracts.evaluation import (
    EvalReport,
    EvalRunRead,
    EvalRunRequest,
    MetricResult,
)
from nexus_observability.logging import get_logger
from nexus_security.tenant import TenantContext
from retrieval_service.application.service import RetrievalService

from evaluation_service.application import metrics as M
from evaluation_service.application.datasets import DatasetLoader
from evaluation_service.infrastructure.models import EvaluationRun

logger = get_logger(__name__)

AnswerProvider = Callable[[TenantContext, str], Awaitable[tuple[str, list[str]]]]


class EvaluationService:
    def __init__(
        self,
        database: Database,
        retrieval: RetrievalService,
        *,
        datasets_dir: str | Path | None = None,
        answer_fn: AnswerProvider | None = None,
    ) -> None:
        self._database = database
        self._retrieval = retrieval
        self._datasets = DatasetLoader(datasets_dir)
        self._answer_fn = answer_fn

    def list_datasets(self) -> list[str]:
        return self._datasets.list_datasets()

    async def run(self, tenant: TenantContext, request: EvalRunRequest) -> EvalReport:
        tenant.require(Permission.EVALUATION_RUN)
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before running an evaluation.", code="workspace_required"
            )
        dataset = self._datasets.load(request.dataset_name)

        async with self._database.transaction() as session:
            run = EvaluationRun(
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                created_by=tenant.user_id,
                dataset_name=dataset.name,
                dataset_version=dataset.version,
                status=EvaluationStatus.RUNNING,
                top_k=request.top_k,
                strategy=request.strategy,
                case_count=len(dataset.cases),
                metrics={},
                per_case=[],
                started_at=utcnow(),
            )
            session.add(run)
            await session.flush()
            run_id = run.id

        try:
            per_case: list[dict[str, object]] = []
            recall_scores: list[float] = []
            precision_scores: list[float] = []
            mrr_scores: list[float] = []
            ndcg_scores: list[float] = []
            faithfulness_scores: list[float] = []
            relevancy_scores: list[float] = []
            context_precision_scores: list[float] = []
            context_recall_scores: list[float] = []

            for case in dataset.cases:
                search = await self._retrieval.search(
                    tenant,
                    query=case.question,
                    top_k=request.top_k,
                    strategy=request.strategy,  # type: ignore[arg-type]
                )
                chunk_ids = [str(result.chunk_id) for result in search.results]
                document_titles = [result.document_title for result in search.results]

                if case.relevant_chunk_ids:
                    retrieved_ids = chunk_ids
                    relevant_ids = case.relevant_chunk_ids
                else:
                    retrieved_ids = document_titles
                    relevant_ids = case.relevant_document_titles

                recall = M.recall_at_k(retrieved_ids, relevant_ids, request.top_k)
                precision = M.precision_at_k(retrieved_ids, relevant_ids, request.top_k)
                mrr = M.mean_reciprocal_rank(retrieved_ids, relevant_ids)
                ndcg = M.ndcg_at_k(
                    retrieved_ids, dict.fromkeys(relevant_ids, 1.0), request.top_k
                )
                recall_scores.append(recall)
                precision_scores.append(precision)
                mrr_scores.append(mrr)
                ndcg_scores.append(ndcg)

                case_result: dict[str, object] = {
                    "case_id": case.id,
                    "question": case.question,
                    "retrieved": retrieved_ids[: request.top_k],
                    "relevant": relevant_ids,
                    "recall_at_k": round(recall, 4),
                    "precision_at_k": round(precision, 4),
                    "mrr": round(mrr, 4),
                    "ndcg_at_k": round(ndcg, 4),
                }

                if request.include_answer_quality and self._answer_fn is not None:
                    answer, contexts = await self._answer_fn(tenant, case.question)
                    faith = M.faithfulness(answer, contexts)
                    relevancy = M.answer_relevancy(answer, case.question)
                    ctx_precision = M.context_precision(
                        contexts, (case.expected_answer or case.question).split()
                    )
                    ctx_recall = M.context_recall(
                        contexts, (case.expected_answer or case.question).split()
                    )
                    faithfulness_scores.append(faith)
                    relevancy_scores.append(relevancy)
                    context_precision_scores.append(ctx_precision)
                    context_recall_scores.append(ctx_recall)
                    case_result.update(
                        {
                            "faithfulness": round(faith, 4),
                            "answer_relevancy": round(relevancy, 4),
                            "context_precision": round(ctx_precision, 4),
                            "context_recall": round(ctx_recall, 4),
                        }
                    )
                per_case.append(case_result)

            aggregate: dict[str, float | str] = {
                f"recall@{request.top_k}": round(_mean(recall_scores), 4),
                f"precision@{request.top_k}": round(_mean(precision_scores), 4),
                "mrr": round(_mean(mrr_scores), 4),
                f"ndcg@{request.top_k}": round(_mean(ndcg_scores), 4),
            }
            if faithfulness_scores:
                aggregate.update(
                    {
                        "faithfulness": round(_mean(faithfulness_scores), 4),
                        "answer_relevancy": round(_mean(relevancy_scores), 4),
                        "context_precision": round(_mean(context_precision_scores), 4),
                        "context_recall": round(_mean(context_recall_scores), 4),
                    }
                )
            else:
                aggregate["answer_quality"] = "not_run"

            async with self._database.transaction() as session:
                stored = await session.get(EvaluationRun, run_id)
                if stored is not None:
                    stored.status = EvaluationStatus.COMPLETED
                    stored.metrics = aggregate
                    stored.per_case = per_case
                    stored.finished_at = utcnow()
        except Exception as exc:
            async with self._database.transaction() as session:
                stored = await session.get(EvaluationRun, run_id)
                if stored is not None:
                    stored.status = EvaluationStatus.FAILED
                    stored.error_message = str(exc)[:990]
                    stored.finished_at = utcnow()
            logger.warning(
                "evaluation run failed",
                extra={"run_id": str(run_id), "error_type": type(exc).__name__},
            )
            raise

        logger.info(
            "evaluation run completed",
            extra={"run_id": str(run_id), "cases": len(dataset.cases), "metrics": aggregate},
        )
        return await self.get_report(tenant, run_id, per_case=per_case)

    async def get_run(self, tenant: TenantContext, run_id: UUID) -> EvalRunRead:
        tenant.require(Permission.EVALUATION_READ)
        async with self._database.read_only() as session:
            run = await session.get(EvaluationRun, run_id)
            if run is None or run.organization_id != tenant.organization_id:
                from nexus_common.exceptions import NotFoundError

                raise NotFoundError("Evaluation run not found.")
            return self._to_read(run)

    async def list_runs(self, tenant: TenantContext, params: PageParams) -> Page[EvalRunRead]:
        tenant.require(Permission.EVALUATION_READ)
        from sqlalchemy import func, select

        async with self._database.read_only() as session:
            conditions = [EvaluationRun.organization_id == tenant.organization_id]
            if tenant.workspace_id is not None:
                conditions.append(EvaluationRun.workspace_id == tenant.workspace_id)
            statement = (
                select(EvaluationRun)
                .where(*conditions)
                .order_by(EvaluationRun.created_at.desc())
                .offset(params.offset)
                .limit(params.limit)
            )
            runs = list((await session.execute(statement)).scalars().all())
            total = int(
                (
                    await session.execute(
                        select(func.count(EvaluationRun.id)).where(*conditions)
                    )
                ).scalar_one()
            )
            items = [self._to_read(run) for run in runs]
        return Page.build(items, page=params.page, size=params.size, total=total)

    async def get_report(
        self, tenant: TenantContext, run_id: UUID, *, per_case: list[dict[str, object]] | None = None
    ) -> EvalReport:
        run = await self.get_run(tenant, run_id)
        metric_results = [
            MetricResult(name=name, value=value if isinstance(value, float) else 0.0)
            for name, value in run.metrics.items()
            if isinstance(value, (int, float))
        ]
        summary = (
            f"{run.case_count} cases evaluated with strategy '{run.strategy}' at k={run.top_k}. "
            "Retrieval metrics are exact; answer-quality metrics are lexical heuristics."
        )
        return EvalReport(
            run=run, metrics=metric_results, per_case=per_case or [], summary=summary
        )

    @staticmethod
    def _to_read(run: EvaluationRun) -> EvalRunRead:
        return EvalRunRead(
            id=run.id,
            workspace_id=run.workspace_id,
            dataset_name=run.dataset_name,
            dataset_version=run.dataset_version,
            status=run.status,
            top_k=run.top_k,
            strategy=run.strategy,
            metrics=run.metrics or {},
            case_count=run.case_count,
            error_message=run.error_message,
            started_at=run.started_at,
            finished_at=run.finished_at,
            created_at=run.created_at,
        )


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


__all__ = ["AnswerProvider", "EvaluationService"]
