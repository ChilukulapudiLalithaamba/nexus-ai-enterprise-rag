"use client";

import { useAuth } from "@/components/providers/auth-provider";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { useResource } from "@/lib/hooks";

export default function EvaluationPage() {
  const { api } = useAuth();
  const datasets = useResource(() => api.listEvaluationDatasets(), { key: "evaluation-datasets" });
  const runs = useResource(() => api.listEvaluationRuns(), { key: "evaluation-runs" });
  const metrics = useResource(() => api.getEvaluationMetrics(), { key: "evaluation-metrics" });

  return (
    <div className="space-y-6">
      <PageHeader title="AI evaluation" description="Run and inspect retrieval and agent evaluations." />

      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader>
            <CardTitle>Datasets</CardTitle>
            <CardDescription>Available evaluation datasets</CardDescription>
          </CardHeader>
          <CardContent>
            {datasets.loading ? (
              <LoadingState rows={2} />
            ) : datasets.error ? (
              <ErrorState message={datasets.error} onRetry={datasets.reload} />
            ) : datasets.data && datasets.data.length > 0 ? (
              <ul className="space-y-1 text-sm">
                {datasets.data.map((dataset) => (
                  <li key={dataset}>{dataset}</li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No datasets" description="No evaluation datasets are available." />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Metrics</CardTitle>
            <CardDescription>Aggregate evaluation metrics</CardDescription>
          </CardHeader>
          <CardContent>
            {metrics.loading ? (
              <LoadingState rows={2} />
            ) : metrics.error ? (
              <ErrorState message={metrics.error} onRetry={metrics.reload} />
            ) : metrics.data ? (
              <pre className="overflow-x-auto text-xs">{JSON.stringify(metrics.data, null, 2)}</pre>
            ) : (
              <EmptyState title="No metrics" description="Run an evaluation to see metrics." />
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Runs</CardTitle>
            <CardDescription>Recent evaluation runs</CardDescription>
          </CardHeader>
          <CardContent>
            {runs.loading ? (
              <LoadingState rows={2} />
            ) : runs.error ? (
              <ErrorState message={runs.error} onRetry={runs.reload} />
            ) : runs.data && runs.data.items.length > 0 ? (
              <ul className="space-y-2 text-sm">
                {runs.data.items.map((run) => (
                  <li key={run.id}>
                    <span className="font-medium">{run.dataset_name}</span> · {run.status}
                  </li>
                ))}
              </ul>
            ) : (
              <EmptyState title="No runs" description="No evaluation has been run yet." />
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
