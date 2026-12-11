"""Evaluation service: retrieval metrics, strategy comparison and run history.

Retrieval metrics are exact over ranked id/title lists. Answer-quality metrics
need an ``answer_fn`` (wired to the generation service); otherwise they are
reported as ``not_run`` instead of being invented.

Queries with no labelled relevant item are reported as ``undefined`` and are
skipped in averages; they are never counted as perfect or as zero success.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import UUID

from nexus_common.db.session import Database
from nexus_common.enums import EvaluationStatus, Permission
from nexus_common.exceptions import ConflictError, NotFoundError
from nexus_common.pagination import Page, PageParams
from nexus_common.time import utcnow
from nexus_contracts.evaluation import (
    COMPARISON_STRATEGIES,
    STRATEGY_LABELS,
    ComparisonReport,
    ComparisonRequest,
    EvalReport,
    EvalRunRead,
    EvalRunRequest,
    MetricResult,
    StrategyComparison,
)
from nexus_observability.logging import get_logger
from nexus_security.tenant import TenantContext
from retrieval_service.application.service import RetrievalService

from evaluation_service.application import metrics as M
from evaluation_service.application.agent_evaluator import evaluate_agent_execution
from evaluation_service.application.citation_evaluator import evaluate_citations
from evaluation_service.application.datasets import DatasetLoader
from evaluation_service.infrastructure.models import EvaluationRun

logger = get_logger(__name__)

AnswerProvider = Callable[[TenantContext, str], Awaitable[tuple[str, list[str]]]]


@dataclass
class _Outcome:
    """Aggregated result of running one dataset with one strategy."""

    metrics: dict[str, float] = field(default_factory=dict)
    per_case: list[dict[str, object]] = field(default_factory=list)
    latencies: list[float] = field(default_factory=list)
    rerank_latencies: list[float] = field(default_factory=list)
    dense_candidates: list[int] = field(default_factory=list)
    lexical_candidates: list[int] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cases_without_relevance: int = 0
    reranked_results: bool = False


class EvaluationService:
    def __init__(
        self,
        database: Database,
        retrieval: RetrievalService,
        *,
        datasets_dir: str | Path | None = None,
        answer_fn: AnswerProvider | None = None,
        agents: Any = None,
    ) -> None:
        self._database = database
        self._retrieval = retrieval
        self._datasets = DatasetLoader(datasets_dir)
        self._answer_fn = answer_fn
        self._agents = agents

    def list_datasets(self) -> list[str]:
        return self._datasets.list_datasets()

    def get_dataset(self, name: str) -> dict[str, object]:
        dataset = self._datasets.load(name)
        return dataset.model_dump(mode="json")

    def evaluate_citations(
        self,
        citation_ids: list[str],
        retrieved_ids: list[str],
        *,
        expected_minimum: int = 1,
    ) -> dict[str, object]:
        result = evaluate_citations(citation_ids, retrieved_ids, expected_minimum=expected_minimum)
        return {
            "total_citations": result.total_citations,
            "valid_citations": result.valid_citations,
            "missing_citations": result.missing_citations,
            "unsupported_citations": result.unsupported_citations,
            "coverage": result.coverage,
            "correctness": result.correctness,
        }

    async def evaluate_agent_run(self, tenant: TenantContext, execution_id: UUID) -> dict[str, object]:
        tenant.require(Permission.EVALUATION_RUN)
        tenant.require(Permission.AGENT_READ)
        if self._agents is None:
            raise ConflictError("Agent service is not available.", code="agent_service_unavailable")
        execution = await self._agents.get_execution(tenant, execution_id)
        payload = execution.model_dump(mode="json")
        result = evaluate_agent_execution(payload)
        return {
            "execution_id": str(execution_id),
            "completed": result.completed,
            "approval_required": result.approval_required,
            "approval_handled": result.approval_handled,
            "citation_count": result.citation_count,
            "evidence_count": result.evidence_count,
            "iteration_count": result.iteration_count,
            "max_iterations_respected": result.max_iterations_respected,
            "has_error": result.has_error,
        }

    async def metrics_summary(self, tenant: TenantContext) -> dict[str, object]:
        tenant.require(Permission.EVALUATION_RUN)
        page = await self.list_runs(tenant, PageParams(page=1, size=100))
        return {
            "run_count": page.total,
            "completed_runs": sum(1 for item in page.items if item.status.value == "completed"),
            "failed_runs": sum(1 for item in page.items if item.status.value == "failed"),
        }
    # --------------------------------------------------------------- single run
    async def run(self, tenant: TenantContext, request: EvalRunRequest) -> EvalReport:
        tenant.require(Permission.EVALUATION_RUN)
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before running an evaluation.", code="workspace_required"
            )
        dataset = self._datasets.load(request.dataset_name)
        run_id = await self._create_run(
            tenant,
            dataset=dataset.name,
            dataset_version=dataset.version,
            strategy=request.strategy,
            top_k=request.top_k,
            case_count=len(dataset.cases),
        )
        try:
            outcome, answer_metrics = await self._evaluate(
                tenant,
                dataset=dataset,
                top_k=request.top_k,
                strategy=request.strategy,
                include_answer_quality=request.include_answer_quality,
            )
            aggregate: dict[str, float | str | int] = {
                **outcome.metrics,
                "cases_without_relevance": outcome.cases_without_relevance,
                "average_latency_ms": _mean(outcome.latencies),
                "p95_latency_ms": _p95(outcome.latencies),
                "average_dense_candidates": _mean(outcome.dense_candidates),
                "average_lexical_candidates": _mean(outcome.lexical_candidates),
            }
            aggregate.update(answer_metrics)
            if not answer_metrics:
                aggregate["answer_quality"] = "not_run"
            await self._finish_run(
                run_id, status=EvaluationStatus.COMPLETED, metrics=aggregate, per_case=outcome.per_case
            )
        except Exception as exc:
            await self._finish_run(run_id, status=EvaluationStatus.FAILED, error=str(exc)[:990])
            logger.warning(
                "evaluation run failed",
                extra={"run_id": str(run_id), "error_type": type(exc).__name__},
            )
            raise

        logger.info(
            "evaluation run completed",
            extra={"run_id": str(run_id), "cases": len(dataset.cases), "metrics": aggregate},
        )
        report = await self.get_report(tenant, run_id, per_case=outcome.per_case)
        return report

    # ---------------------------------------------------------------- compare
    async def compare(self, tenant: TenantContext, request: ComparisonRequest) -> ComparisonReport:
        """Run the same dataset through several strategies and compare them."""
        tenant.require(Permission.EVALUATION_RUN)
        if tenant.workspace_id is None:
            raise ConflictError(
                "Select a workspace before running a comparison.", code="workspace_required"
            )
        dataset = self._datasets.load(request.dataset_name)
        strategies = request.strategies or list(COMPARISON_STRATEGIES)
        run_id = await self._create_run(
            tenant,
            dataset=dataset.name,
            dataset_version=dataset.version,
            strategy="comparison",
            top_k=request.top_k,
            case_count=len(dataset.cases),
        )
        comparisons: list[StrategyComparison] = []
        flattened: dict[str, float] = {}
        try:
            for name in strategies:
                rerank, multi_query = _flags(name)
                outcome, _ = await self._evaluate(
                    tenant,
                    dataset=dataset,
                    top_k=request.top_k,
                    strategy=_base_strategy(name),
                    rerank=rerank,
                    multi_query=multi_query,
                )
                metric_values = {
                    key: round(value, 4) for key, value in outcome.metrics.items()
                }
                comparison = StrategyComparison(
                    name=name,
                    label=STRATEGY_LABELS.get(name, name),
                    rerank_requested=rerank,
                    multi_query_requested=multi_query,
                    reranked_results=outcome.reranked_results,
                    metrics=metric_values,
                    latency_ms={
                        "average": round(_mean(outcome.latencies), 2),
                        "p95": round(_p95(outcome.latencies), 2),
                        "rerank_average": round(_mean(outcome.rerank_latencies), 2),
                    },
                    candidate_counts={
                        "dense": round(_mean(outcome.dense_candidates), 1),
                        "lexical": round(_mean(outcome.lexical_candidates), 1),
                    },
                    cases_without_relevance=outcome.cases_without_relevance,
                    warnings=sorted(set(outcome.warnings)),
                    per_case=outcome.per_case,
                )
                comparisons.append(comparison)
                for key, value in metric_values.items():
                    flattened[f"{name}.{key}"] = value
            best_by_metric = _best_by_metric(comparisons)
            best_by_metric["latency_ms"] = min(
                comparisons, key=lambda item: item.latency_ms.get("average", float("inf"))
            ).name
            await self._finish_run(
                run_id,
                status=EvaluationStatus.COMPLETED,
                metrics={
                    **flattened,
                    "average_latency_ms": round(
                        _mean([item.latency_ms["average"] for item in comparisons]), 2
                    ),
                },
                per_case=[],
            )
        except Exception as exc:
            await self._finish_run(run_id, status=EvaluationStatus.FAILED, error=str(exc)[:990])
            raise

        k = request.top_k
        summary = (
            f"{len(dataset.cases)} cases at k={k} on dataset '{dataset.name}'. "
            "Every strategy used the same dataset and index. "
            "Scores describe this corpus and configuration only. "
            "Best rows are the highest value per metric; check per-case results and "
            "latency before choosing a default."
        )
        return ComparisonReport(
            run_id=run_id,
            dataset_name=dataset.name,
            dataset_version=dataset.version,
            top_k=k,
            generated_at=utcnow(),
            case_count=len(dataset.cases),
            strategies=comparisons,
            best_by_metric=best_by_metric,
            summary=summary,
        )

    # ----------------------------------------------------------------- helpers
    async def _evaluate(
        self,
        tenant: TenantContext,
        *,
        dataset,
        top_k: int,
        strategy: str,
        rerank: bool = False,
        multi_query: bool = False,
        include_answer_quality: bool = False,
    ) -> tuple[_Outcome, dict[str, float]]:
        outcome = _Outcome()
        precision: list[float | None] = []
        recall: list[float | None] = []
        mrr: list[float | None] = []
        ndcg: list[float | None] = []
        hit: list[float | None] = []
        average_precision: list[float | None] = []
        answer_metrics: dict[str, float] = {}
        faith: list[float] = []
        relevancy: list[float] = []
        ctx_precision: list[float] = []
        ctx_recall: list[float] = []

        for case in dataset.cases:
            started = time.perf_counter()
            search = await self._retrieval.search(
                tenant,
                query=case.question,
                top_k=top_k,
                strategy=strategy,  # type: ignore[arg-type]
                rerank=rerank,
                multi_query=multi_query,
            )
            elapsed = (time.perf_counter() - started) * 1000
            chunk_ids = [str(result.chunk_id) for result in search.results]
            document_titles = [result.document_title for result in search.results]
            if case.relevant_chunk_ids:
                retrieved_ids = chunk_ids
                grades = dict.fromkeys(case.relevant_chunk_ids, 1.0)
            else:
                retrieved_ids = document_titles
                grades = {
                    title: float(grade)
                    for title, grade in case.relevance_grades.items()
                    if grade > 0
                }
                if not grades:
                    grades = dict.fromkeys(case.relevant_document_titles, 1.0)

            metrics = M.evaluate_ranking(retrieved_ids, grades, top_k)
            if not grades:
                outcome.cases_without_relevance += 1
            precision.append(metrics.precision)
            recall.append(metrics.recall)
            mrr.append(metrics.mrr)
            ndcg.append(metrics.ndcg)
            hit.append(metrics.hit_rate)
            average_precision.append(metrics.average_precision)
            outcome.latencies.append(elapsed)
            outcome.rerank_latencies.append(search.timings.rerank_ms)
            outcome.dense_candidates.append(search.candidate_counts.get("dense", 0))
            outcome.lexical_candidates.append(search.candidate_counts.get("lexical", 0))
            outcome.warnings.extend(search.warnings)
            outcome.reranked_results = outcome.reranked_results or search.reranked

            case_result: dict[str, object] = {
                "case_id": case.id,
                "question": case.question,
                "retrieved": retrieved_ids[:top_k],
                "relevant": sorted(grades),
                "metrics_defined": bool(grades),
                "recall_at_k": _round_or_none(metrics.recall),
                "precision_at_k": _round_or_none(metrics.precision),
                "mrr": _round_or_none(metrics.mrr),
                "ndcg_at_k": _round_or_none(metrics.ndcg),
                "hit_rate_at_k": _round_or_none(metrics.hit_rate),
                "map_at_k": _round_or_none(metrics.average_precision),
                "latency_ms": round(elapsed, 2),
                "reranked": search.reranked,
            }
            if include_answer_quality and self._answer_fn is not None:
                answer, contexts = await self._answer_fn(tenant, case.question)
                faith.append(M.faithfulness(answer, contexts))
                relevancy.append(M.answer_relevancy(answer, case.question))
                ctx_precision.append(
                    M.context_precision(contexts, (case.expected_answer or case.question).split())
                )
                ctx_recall.append(
                    M.context_recall(contexts, (case.expected_answer or case.question).split())
                )
                case_result.update(
                    {
                        "faithfulness": round(faith[-1], 4),
                        "answer_relevancy": round(relevancy[-1], 4),
                        "context_precision": round(ctx_precision[-1], 4),
                        "context_recall": round(ctx_recall[-1], 4),
                    }
                )
            outcome.per_case.append(case_result)

        outcome.metrics = {
            f"recall@{top_k}": round(M.mean_defined(recall), 4),
            f"precision@{top_k}": round(M.mean_defined(precision), 4),
            "mrr": round(M.mean_defined(mrr), 4),
            f"ndcg@{top_k}": round(M.mean_defined(ndcg), 4),
            f"hit_rate@{top_k}": round(M.mean_defined(hit), 4),
            f"map@{top_k}": round(M.mean_defined(average_precision), 4),
        }
        if faith:
            answer_metrics = {
                "faithfulness": round(_mean(faith), 4),
                "answer_relevancy": round(_mean(relevancy), 4),
                "context_precision": round(_mean(ctx_precision), 4),
                "context_recall": round(_mean(ctx_recall), 4),
            }
        return outcome, answer_metrics

    async def _create_run(
        self,
        tenant: TenantContext,
        *,
        dataset: str,
        dataset_version: str,
        strategy: str,
        top_k: int,
        case_count: int,
    ) -> UUID:
        async with self._database.transaction() as session:
            run = EvaluationRun(
                organization_id=tenant.organization_id,
                workspace_id=tenant.workspace_id,
                created_by=tenant.user_id,
                dataset_name=dataset,
                dataset_version=dataset_version,
                status=EvaluationStatus.RUNNING,
                top_k=top_k,
                strategy=strategy,
                case_count=case_count,
                metrics={},
                per_case=[],
                started_at=utcnow(),
            )
            session.add(run)
            await session.flush()
            return run.id

    async def _finish_run(
        self,
        run_id: UUID,
        *,
        status: EvaluationStatus,
        metrics: dict[str, Any] | None = None,
        per_case: list[dict[str, object]] | None = None,
        error: str | None = None,
    ) -> None:
        async with self._database.transaction() as session:
            stored = await session.get(EvaluationRun, run_id)
            if stored is None:
                return
            stored.status = status
            if metrics is not None:
                stored.metrics = metrics
            if per_case is not None:
                stored.per_case = per_case
            if error is not None:
                stored.error_message = error
            stored.finished_at = utcnow()

    async def get_run(self, tenant: TenantContext, run_id: UUID) -> EvalRunRead:
        tenant.require(Permission.EVALUATION_READ)
        async with self._database.read_only() as session:
            run = await session.get(EvaluationRun, run_id)
            if run is None or run.organization_id != tenant.organization_id:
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
            MetricResult(name=name, value=float(value))
            for name, value in run.metrics.items()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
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


def _base_strategy(name: str) -> str:
    return "hybrid" if name.startswith("hybrid") else name


def _flags(name: str) -> tuple[bool, bool]:
    return name == "hybrid_rerank", name == "hybrid_multi_query"


def _best_by_metric(comparisons: list[StrategyComparison]) -> dict[str, str]:
    best: dict[str, str] = {}
    if not comparisons:
        return best
    metric_names = sorted({key for item in comparisons for key in item.metrics})
    for metric in metric_names:
        winner = max(
            comparisons, key=lambda item: item.metrics.get(metric, float("-inf"))
        )
        best[metric] = winner.name
    return best


def _round_or_none(value: float | None) -> float | None:
    return None if value is None else round(value, 4)


def _mean(values: list[float] | list[int]) -> float:
    return sum(values) / len(values) if values else 0.0


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(0.95 * len(ordered) + 0.999999) - 1))
    return ordered[index]


__all__ = ["AnswerProvider", "EvaluationService"]
