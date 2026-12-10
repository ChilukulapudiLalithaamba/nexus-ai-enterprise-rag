"use client";

import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader, StatCard } from "@/components/ui/page-header";
import { ErrorState, LoadingState, Skeleton } from "@/components/ui/states";
import { formatMs } from "@/lib/format";
import { useResource } from "@/lib/hooks";

function renderValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "true" : "false";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export default function HealthPage() {
  const { api } = useAuth();
  const [refreshKey, setRefreshKey] = useState(0);

  const health = useResource(
    async () => {
      const [healthResponse, readiness] = await Promise.all([api.health(), api.readiness()]);
      return { health: healthResponse, readiness };
    },
    { key: `health-${refreshKey}` },
  );

  if (health.loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-56" />
        <LoadingState rows={4} />
      </div>
    );
  }

  if (health.error || !health.data) {
    return <ErrorState message={health.error ?? "No health data"} onRetry={health.reload} />;
  }

  const { health: summary, readiness } = health.data;
  const components = Object.entries(summary.components ?? {});
  const checks = Object.entries(readiness.checks ?? {});

  return (
    <div className="space-y-6">
      <PageHeader
        title="System health"
        description="Live values from /health, /health/ready and /health/components. Nothing on this page is simulated."
        actions={
          <Button variant="outline" size="sm" onClick={() => setRefreshKey((value) => value + 1)}>
            Refresh
          </Button>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Readiness" value={readiness.status} tone={readiness.status === "ready" ? "positive" : "warning"} />
        <StatCard label="Environment" value={summary.environment} hint={`version ${summary.version}`} />
        <StatCard label="Uptime" value={`${Math.round(summary.uptime_seconds / 60)} min`} />
        <StatCard
          label="Orchestrator"
          value={summary.orchestrator.mode}
          hint={summary.orchestrator.langgraph_installed ? "LangGraph installed" : "LangGraph not installed"}
        />
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Dependency checks</CardTitle>
          <CardDescription>Database and provider status reported by the API</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          <table className="w-full text-left text-sm">
            <thead className="border-y border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="px-5 py-2 font-medium">Check</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-3 py-2 font-medium">Detail</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {checks.map(([name, check]) => (
                <tr key={name}>
                  <td className="px-5 py-2.5 text-xs font-medium">{name.replace(/_/g, " ")}</td>
                  <td className="px-3 py-2.5">
                    <StatusBadge status={check.status} />
                  </td>
                  <td className="px-3 py-2.5 text-xs text-muted-foreground">
                    {check.error
                      ? check.error
                      : check.latency_ms !== undefined
                        ? `latency ${formatMs(check.latency_ms)}`
                        : check.provider ?? "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </CardContent>
      </Card>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Active configuration</CardTitle>
            <CardDescription>Non-secret settings reported by the API</CardDescription>
          </CardHeader>
          <CardContent className="space-y-1.5">
            {components.map(([key, value]) => (
              <div
                key={key}
                className="flex items-start justify-between gap-4 border-b border-border/60 py-1 last:border-0"
              >
                <span className="font-mono text-[11px] text-muted-foreground">{key}</span>
                <span className="max-w-[60%] break-all text-right text-[11px]">{renderValue(value)}</span>
              </div>
            ))}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>What is not measured</CardTitle>
            <CardDescription>Honest scope of this foundation</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-xs text-muted-foreground">
            <p>· No GPU metrics: models run on CPU or a local Ollama server.</p>
            <p>· Prometheus history is not retained by the app; scrape /metrics.</p>
            <p>· Distributed tracing needs an OTLP exporter (OTEL_ENABLED).</p>
            <p>· The SQLite development path uses Python scoring, not pgvector ANN.</p>
            <div className="pt-2">
              <Badge variant="outline">provider: {String(summary.components.llm_provider ?? "—")}</Badge>{" "}
              <Badge variant="outline">embeddings: {String(summary.components.embedding_provider ?? "—")}</Badge>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
