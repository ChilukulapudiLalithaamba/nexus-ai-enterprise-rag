"use client";

import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader, StatCard } from "@/components/ui/page-header";
import { ErrorState, LoadingState, Skeleton } from "@/components/ui/states";
import { useResource } from "@/lib/hooks";

export default function ObservabilityPage() {
  const { api } = useAuth();

  const data = useResource(
    async () => {
      const [health, summary, traces, errors, alerts] = await Promise.all([
        api.observabilityHealth(),
        api.observabilitySummary(),
        api.observabilityTraces({ page: 1, size: 20 }),
        api.observabilityErrors({ page: 1, size: 20 }),
        api.observabilityAlerts({ page: 1, size: 20 }),
      ]);
      return { health, summary, traces, errors, alerts };
    },
    { key: "observability" },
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
    return <ErrorState message={data.error ?? "No observability data"} onRetry={data.reload} />;
  }

  const { summary, traces, errors, alerts } = data.data;
  const traceItems = (traces.items as Array<Record<string, unknown>>) ?? [];
  const errorItems = (errors.items as Array<Record<string, unknown>>) ?? [];
  const alertItems = (alerts.items as Array<Record<string, unknown>>) ?? [];
  const latency = (summary.latency_ms as Record<string, unknown>) ?? {};

  return (
    <div className="space-y-6">
      <PageHeader
        title="Observability"
        description="Real telemetry from the API. Values come from stored traces, errors and alerts."
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Traces" value={Number(summary.trace_count ?? 0)} />
        <StatCard label="Errors" value={Number(summary.error_count ?? 0)} />
        <StatCard label="Active alerts" value={Number(summary.active_alerts ?? 0)} />
        <StatCard label="Error rate" value={`${Math.round(Number(summary.error_rate ?? 0) * 100)}%`} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Latency percentiles</CardTitle>
            <CardDescription>From recent traces</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {["p50", "p95", "p99", "max"].map((key) => (
              <div key={key} className="flex items-center justify-between text-sm">
                <span className="text-muted-foreground">{key}</span>
                <span className="font-medium tabular-nums">{String(latency[key] ?? "—")} ms</span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Metrics counters</CardTitle>
            <CardDescription>Tenant-scoped</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {Object.entries((summary.metrics as Record<string, unknown>) ?? {}).map(([key, value]) => (
              <div key={key} className="flex items-center justify-between text-sm">
                <span className="text-muted-foreground">{key.replace(/_/g, " ")}</span>
                <span className="font-medium tabular-nums">{String(value)}</span>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Recent traces</CardTitle>
          <CardDescription>Newest first</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {traceItems.length === 0 ? (
            <p className="px-5 py-4 text-xs text-muted-foreground">No traces yet.</p>
          ) : (
            <table className="w-full text-left text-sm">
              <thead className="border-y border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th className="px-5 py-2 font-medium">Operation</th>
                  <th className="px-3 py-2 font-medium">Status</th>
                  <th className="px-3 py-2 font-medium">Duration</th>
                  <th className="px-3 py-2 font-medium">Trace ID</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {traceItems.map((trace) => (
                  <tr key={String(trace.trace_id)}>
                    <td className="px-5 py-2.5 text-xs">{String(trace.operation)}</td>
                    <td className="px-3 py-2.5">
                      <Badge variant={trace.status === "ok" ? "secondary" : "destructive"}>{String(trace.status)}</Badge>
                    </td>
                    <td className="px-3 py-2.5 text-xs tabular-nums">{Number(trace.duration_ms).toFixed(1)} ms</td>
                    <td className="px-3 py-2.5 font-mono text-[10px]">{String(trace.trace_id).slice(0, 12)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Recent errors</CardTitle>
            <CardDescription>Sanitized messages</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {errorItems.length === 0 ? (
              <p className="text-xs text-muted-foreground">No errors recorded.</p>
            ) : (
              errorItems.map((err) => (
                <div key={String(err.error_id)} className="flex items-center justify-between text-sm">
                  <span className="text-muted-foreground">{String(err.category)}</span>
                  <Badge variant="secondary">{String(err.message)}</Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Active alerts</CardTitle>
            <CardDescription>Configurable thresholds</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2">
            {alertItems.length === 0 ? (
              <p className="text-xs text-muted-foreground">No active alerts.</p>
            ) : (
              alertItems.map((alert) => (
                <div key={String(alert.alert_id)} className="flex items-center justify-between text-sm">
                  <span className="text-muted-foreground">{String(alert.rule)}</span>
                  <Badge variant="destructive">{String(alert.severity)}</Badge>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
