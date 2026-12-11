"use client";

import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader, StatCard } from "@/components/ui/page-header";
import { ErrorState, LoadingState, Skeleton } from "@/components/ui/states";
import { useResource } from "@/lib/hooks";

export default function AnalyticsPage() {
  const { api } = useAuth();

  const data = useResource(
    async () => {
      const [feedback, metrics] = await Promise.all([api.feedbackSummary(), api.observabilityMetrics()]);
      return { feedback, metrics };
    },
    { key: "analytics" },
  );

  if (data.loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <LoadingState rows={4} />
      </div>
    );
  }

  if (data.error || !data.data) {
    return <ErrorState message={data.error ?? "No analytics data"} onRetry={data.reload} />;
  }

  const { feedback, metrics } = data.data;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Analytics"
        description="Quality feedback and tenant-scoped operational counters. Values come from the API."
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Feedback items" value={feedback.total} />
        <StatCard label="Executions" value={Number(metrics.agent_executions ?? 0)} />
        <StatCard label="Approvals" value={Number(metrics.approvals ?? 0)} />
        <StatCard label="Trace steps" value={Number(metrics.trace_steps ?? 0)} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Feedback by rating</CardTitle>
            <CardDescription>Counts from the current workspace</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {Object.entries(feedback.by_rating).length === 0 ? (
              <p className="text-xs text-muted-foreground">No feedback yet.</p>
            ) : (
              Object.entries(feedback.by_rating).map(([rating, count]) => (
                <div key={rating} className="flex items-center justify-between text-sm">
                  <span>{rating.replace(/_/g, " ")}</span>
                  <Badge variant="secondary">{count}</Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Operational metrics</CardTitle>
            <CardDescription>Tenant-scoped counters</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {Object.entries(metrics).map(([key, value]) => (
              <div key={key} className="flex items-center justify-between text-sm">
                <span className="text-muted-foreground">{key.replace(/_/g, " ")}</span>
                <span className="font-medium tabular-nums">{String(value)}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
