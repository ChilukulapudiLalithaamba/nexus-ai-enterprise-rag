"use client";

import { useMemo, useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input, Select } from "@/components/ui/input";
import { PageHeader, StatCard } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import type { ComparisonReport, EvalReport } from "@/lib/api/types";
import { formatDate, formatMs, titleCase } from "@/lib/format";
import { errorMessage, useResource } from "@/lib/hooks";

const STRATEGIES = [
  "hybrid",
  "semantic_only",
  "lexical_only",
  "hybrid_rerank",
  "hybrid_multi_query",
] as const;

export default function EvaluationPage() {
  const { api, hasPermission } = useAuth();
  const { push } = useToast();

  const [datasetName, setDatasetName] = useState("");
  const [topK, setTopK] = useState(5);
  const [strategy, setStrategy] = useState<string>("hybrid");
  const [includeAnswerQuality, setIncludeAnswerQuality] = useState(false);
  const [running, setRunning] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [report, setReport] = useState<EvalReport | null>(null);
  const [comparison, setComparison] = useState<ComparisonReport | null>(null);

  const datasets = useResource(() => api.listEvaluationDatasets(), { key: "evaluation-datasets" });
  const activeDataset = datasetName || datasets.data?.[0] || "";
  const dataset = useResource(() => api.getEvaluationDataset(activeDataset), {
    key: `dataset:${activeDataset}`,
    enabled: Boolean(activeDataset),
  });
  const runs = useResource(() => api.listEvaluationRuns(), { key: "evaluation-runs" });
  const metrics = useResource(() => api.getEvaluationMetrics(), { key: "evaluation-metrics" });

  const canRun = hasPermission("evaluation:run");

  const runMetrics = useMemo(() => {
    if (!report) return [];
    return report.metrics;
  }, [report]);

  const comparisonMetrics = useMemo(() => {
    if (!comparison || comparison.strategies.length === 0) return [];
    const names = new Set<string>();
    for (const item of comparison.strategies) {
      for (const name of Object.keys(item.metrics)) names.add(name);
    }
    return Array.from(names);
  }, [comparison]);

  const startRun = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!activeDataset) return;
    setRunning(true);
    setComparison(null);
    try {
      const result = await api.runEvaluation({
        dataset_name: activeDataset,
        top_k: topK,
        strategy,
        include_answer_quality: includeAnswerQuality,
      });
      setReport(result);
      push({ title: "Evaluation finished", description: result.summary, variant: "success" });
      await Promise.all([runs.reload(), metrics.reload()]);
    } catch (caught) {
      push({ title: "Evaluation failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setRunning(false);
    }
  };

  const compare = async () => {
    if (!activeDataset) return;
    setComparing(true);
    setComparison(null);
    try {
      const result = await api.compareEvaluation({ dataset_name: activeDataset, top_k: topK });
      setComparison(result);
      await runs.reload();
    } catch (caught) {
      push({ title: "Comparison failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setComparing(false);
    }
  };

  const openRun = async (runId: string) => {
    try {
      setReport(await api.getEvaluationRun(runId));
    } catch (caught) {
      push({ title: "Could not load the run", description: errorMessage(caught), variant: "error" });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="AI evaluation"
        description="Run retrieval and answer-quality datasets against the current index and compare strategies."
      />

      <Card>
        <CardHeader>
          <CardTitle>Dataset</CardTitle>
          <CardDescription>Choose a dataset and the settings for the run</CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {datasets.loading ? (
            <LoadingState rows={2} />
          ) : datasets.error ? (
            <ErrorState message={datasets.error} onRetry={datasets.reload} />
          ) : datasets.data && datasets.data.length === 0 ? (
            <EmptyState
              title="No datasets"
              description="No evaluation datasets are available on this deployment."
            />
          ) : (
            <>
              <form onSubmit={startRun} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5 lg:items-end">
                <Field label="Dataset" htmlFor="dataset">
                  <Select
                    id="dataset"
                    value={activeDataset}
                    onChange={(event) => {
                      setDatasetName(event.target.value);
                      setReport(null);
                      setComparison(null);
                    }}
                  >
                    {datasets.data?.map((name) => (
                      <option key={name} value={name}>
                        {name}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field label="Top K" htmlFor="top_k">
                  <Input
                    id="top_k"
                    type="number"
                    min={1}
                    max={20}
                    value={topK}
                    onChange={(event) => setTopK(Number(event.target.value))}
                  />
                </Field>
                <Field label="Strategy" htmlFor="strategy">
                  <Select
                    id="strategy"
                    value={strategy}
                    onChange={(event) => setStrategy(event.target.value)}
                  >
                    {STRATEGIES.map((name) => (
                      <option key={name} value={name}>
                        {titleCase(name)}
                      </option>
                    ))}
                  </Select>
                </Field>
                <label className="flex items-center gap-2 pb-2 text-xs text-muted-foreground">
                  <input
                    type="checkbox"
                    checked={includeAnswerQuality}
                    onChange={(event) => setIncludeAnswerQuality(event.target.checked)}
                  />
                  Answer quality
                </label>
                <div className="flex gap-2">
                  <Button type="submit" loading={running} disabled={!canRun || !activeDataset}>
                    Run
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    loading={comparing}
                    disabled={!canRun || !activeDataset}
                    onClick={() => void compare()}
                  >
                    Compare
                  </Button>
                </div>
              </form>
              {!canRun ? (
                <p className="text-[11px] text-muted-foreground">
                  Your role can read evaluation results but cannot start a run.
                </p>
              ) : null}

              {dataset.loading ? (
                <LoadingState rows={2} />
              ) : dataset.error ? (
                <ErrorState message={dataset.error} onRetry={dataset.reload} />
              ) : dataset.data ? (
                <div className="space-y-2 text-sm">
                  <p className="text-xs text-muted-foreground">{dataset.data.description ?? "No description."}</p>
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="outline">version {dataset.data.version}</Badge>
                    <Badge variant="secondary">{dataset.data.cases.length} case(s)</Badge>
                  </div>
                  <ul className="space-y-1 text-xs text-muted-foreground">
                    {dataset.data.cases.slice(0, 5).map((item) => (
                      <li key={item.id} className="truncate">
                        · {item.question}
                      </li>
                    ))}
                    {dataset.data.cases.length > 5 ? (
                      <li>· and {dataset.data.cases.length - 5} more</li>
                    ) : null}
                  </ul>
                </div>
              ) : null}
            </>
          )}
        </CardContent>
      </Card>

      {report ? (
        <Card>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Run result</CardTitle>
              <CardDescription>
                {report.run.dataset_name} v{report.run.dataset_version} · {titleCase(report.run.strategy)} · top {report.run.top_k} · {report.run.case_count} case(s)
              </CardDescription>
            </div>
            <Badge variant={report.run.status === "completed" ? "success" : "warning"}>
              {report.run.status}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-4">
            {runMetrics.length === 0 ? (
              <p className="text-xs text-muted-foreground">This run reported no metrics.</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                {runMetrics.map((metric) => (
                  <StatCard
                    key={`${metric.name}:${metric.k ?? ""}`}
                    label={`${metric.name}${metric.k ? `@${metric.k}` : ""}`}
                    value={metric.value.toFixed(3)}
                    hint={metric.description ?? undefined}
                  />
                ))}
              </div>
            )}
            <p className="text-sm">{report.summary}</p>
            {report.per_case && report.per_case.length > 0 ? (
              <details className="rounded-md border border-border p-3 text-xs">
                <summary className="cursor-pointer font-medium">Per-case results ({report.per_case.length})</summary>
                <pre className="mt-2 max-h-64 overflow-auto text-[11px]">
                  {JSON.stringify(report.per_case, null, 2)}
                </pre>
              </details>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {comparison ? (
        <Card>
          <CardHeader>
            <CardTitle>Strategy comparison</CardTitle>
            <CardDescription>
              {comparison.dataset_name} v{comparison.dataset_version} · top {comparison.top_k} · {comparison.case_count} case(s)
            </CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th className="px-5 py-2 font-medium">Strategy</th>
                    {comparisonMetrics.map((name) => (
                      <th key={name} className="px-3 py-2 font-medium">
                        {name}
                      </th>
                    ))}
                    <th className="px-5 py-2 font-medium">Latency</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {comparison.strategies.map((item) => (
                    <tr key={item.name}>
                      <td className="px-5 py-2.5">
                        <p className="font-medium">{item.label}</p>
                        <p className="text-[11px] text-muted-foreground">
                          {item.reranked_results ? "reranked" : "no rerank"}
                          {item.multi_query_requested ? " · multi-query" : ""}
                          {item.cases_without_relevance > 0
                            ? ` · ${item.cases_without_relevance} case(s) without labels`
                            : ""}
                        </p>
                      </td>
                      {comparisonMetrics.map((name) => {
                        const best = comparison.best_by_metric[name] === item.name;
                        return (
                          <td key={name} className={`px-3 py-2.5 tabular-nums ${best ? "font-semibold text-success" : ""}`}>
                            {typeof item.metrics[name] === "number" ? item.metrics[name].toFixed(3) : "—"}
                          </td>
                        );
                      })}
                      <td className="px-5 py-2.5 text-xs text-muted-foreground">
                        {typeof item.latency_ms.average === "number"
                          ? `${formatMs(item.latency_ms.average)} avg`
                          : "—"}
                        {typeof item.latency_ms.p95 === "number"
                          ? ` · ${formatMs(item.latency_ms.p95)} p95`
                          : ""}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="border-t border-border px-5 py-3 text-xs text-muted-foreground">{comparison.summary}</p>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Run history</CardTitle>
            <CardDescription>Newest first · select a run to load its report</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {runs.loading ? (
              <LoadingState rows={3} />
            ) : runs.error ? (
              <div className="p-5">
                <ErrorState message={runs.error} onRetry={runs.reload} />
              </div>
            ) : runs.data && runs.data.items.length === 0 ? (
              <EmptyState title="No runs" description="No evaluation has been run yet." />
            ) : (
              <ul className="divide-y divide-border">
                {runs.data?.items.map((run) => (
                  <li key={run.id}>
                    <button
                      type="button"
                      onClick={() => void openRun(run.id)}
                      className="w-full px-5 py-3 text-left text-sm hover:bg-muted/30"
                    >
                      <span className="flex items-center justify-between gap-2">
                        <span className="font-medium">{run.dataset_name}</span>
                        <Badge variant={run.status === "completed" ? "success" : "warning"}>
                          {run.status}
                        </Badge>
                      </span>
                      <span className="mt-0.5 block text-[11px] text-muted-foreground">
                        {titleCase(run.strategy)} · top {run.top_k} · {formatDate(run.created_at)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Aggregate metrics</CardTitle>
            <CardDescription>Across stored runs in this workspace</CardDescription>
          </CardHeader>
          <CardContent>
            {metrics.loading ? (
              <LoadingState rows={2} />
            ) : metrics.error ? (
              <ErrorState message={metrics.error} onRetry={metrics.reload} />
            ) : metrics.data && Object.keys(metrics.data).length > 0 ? (
              <pre className="max-h-72 overflow-auto text-xs">{JSON.stringify(metrics.data, null, 2)}</pre>
            ) : (
              <EmptyState title="No metrics" description="Run an evaluation to see metrics." />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
