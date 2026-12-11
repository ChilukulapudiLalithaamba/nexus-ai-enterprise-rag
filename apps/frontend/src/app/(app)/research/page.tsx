"use client";

import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { formatDate, formatMs } from "@/lib/format";
import { errorMessage, useResource } from "@/lib/hooks";
import type { AgentExecution, AgentTraceStep } from "@/lib/api/types";

export default function ResearchPage() {
  const { api, hasPermission } = useAuth();
  const { push } = useToast();
  const [question, setQuestion] = useState("");
  const [running, setRunning] = useState(false);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [trace, setTrace] = useState<AgentTraceStep[]>([]);

  const executions = useResource(() => api.listAgentExecutions(30), { key: "agent-executions" });

  const run = async () => {
    const trimmed = question.trim();
    if (!trimmed) return;
    setRunning(true);
    try {
      const result = await api.runResearch({ question: trimmed });
      push({ title: "Research started", description: `Status: ${result.status}`, variant: "success" });
      setQuestion("");
      await executions.reload();
      setSelectedId(result.id);
      const steps = await api.getAgentTrace(result.id);
      setTrace(steps);
    } catch (caught) {
      push({ title: "Research failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setRunning(false);
    }
  };

  const openExecution = async (execution: AgentExecution) => {
    setSelectedId(execution.id);
    try {
      const steps = await api.getAgentTrace(execution.id);
      setTrace(steps);
    } catch (caught) {
      push({ title: "Could not load trace", description: errorMessage(caught), variant: "error" });
    }
  };

  const selected = executions.data?.find((item) => item.id === selectedId) ?? null;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Research and agents"
        description="Run a bounded multi-agent workflow. The workflow may pause for human approval when the workspace policy requires it."
      />

      {hasPermission("agent:run") ? (
        <Card>
          <CardHeader>
            <CardTitle>New research question</CardTitle>
            <CardDescription>Supervisor, research, analysis, citation and verification agents run in sequence.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Textarea
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              placeholder="Compare the two leave policies and identify changed clauses"
              rows={3}
              aria-label="Research question"
            />
            <Button loading={running} disabled={!question.trim()} onClick={() => void run()}>
              Run research
            </Button>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Executions</CardTitle>
            <CardDescription>Recent in this workspace</CardDescription>
          </CardHeader>
          <CardContent className="max-h-[520px] space-y-1 overflow-y-auto p-2">
            {executions.loading ? (
              <LoadingState rows={3} />
            ) : executions.error ? (
              <ErrorState message={executions.error} onRetry={executions.reload} />
            ) : executions.data && executions.data.length === 0 ? (
              <EmptyState title="No executions" description="Run a research question to create one." />
            ) : (
              executions.data?.map((execution) => (
                <button
                  key={execution.id}
                  type="button"
                  onClick={() => void openExecution(execution)}
                  className={`w-full rounded-md px-2 py-2 text-left text-xs hover:bg-muted ${
                    selectedId === execution.id ? "bg-muted font-medium" : ""
                  }`}
                >
                  <span className="line-clamp-2">{execution.question}</span>
                  <span className="mt-0.5 flex items-center gap-2 text-[10px] text-muted-foreground">
                    <Badge variant="secondary">{execution.status}</Badge>
                    {formatDate(execution.created_at)}
                  </span>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Execution detail</CardTitle>
            <CardDescription>
              {selected ? `${selected.mode ?? "research"} · ${selected.step_count} steps` : "Select an execution"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!selected ? (
              <EmptyState title="No execution selected" description="Choose an execution from the list." />
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge>{selected.status}</Badge>
                  <Badge variant="outline">{selected.risk_level} risk</Badge>
                  {selected.approval_id ? (
                    <a href={`/approvals`} className="text-xs font-medium text-primary hover:underline">
                      Open approval
                    </a>
                  ) : null}
                  {(selected.status === "running" || selected.status === "awaiting_approval") ? (
                    <Button
                      variant="outline"
                      size="sm"
                      onClick={async () => {
                        try {
                          await api.cancelAgentExecution(selected.id);
                          push({ title: "Execution cancelled", variant: "success" });
                          await executions.reload();
                        } catch (caught) {
                          push({ title: "Cancel failed", description: errorMessage(caught), variant: "error" });
                        }
                      }}
                    >
                      Cancel
                    </Button>
                  ) : null}
                </div>
                {selected.result ? (
                  <div className="space-y-2">
                    <p className="whitespace-pre-wrap text-sm">{selected.result.answer}</p>
                    {selected.result.gaps.length > 0 ? (
                      <p className="text-xs text-muted-foreground">
                        Gaps: {selected.result.gaps.join("; ")}
                      </p>
                    ) : null}
                    <p className="text-[11px] text-muted-foreground">
                      Verification: {selected.result.verification_status} · confidence{" "}
                      {Math.round(selected.result.confidence * 100)}%
                    </p>
                  </div>
                ) : null}
                {selected.error ? <p className="text-xs text-destructive">{selected.error}</p> : null}

                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Trace
                  </h3>
                  <div className="mt-2 space-y-2">
                    {trace.length === 0 ? (
                      <p className="text-xs text-muted-foreground">No trace steps recorded.</p>
                    ) : (
                      trace.map((step) => (
                        <div key={step.step} className="rounded-md border border-border bg-muted/30 p-3 text-xs">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium">
                              {step.step}. {step.node}
                            </span>
                            <span className="text-muted-foreground">{formatMs(step.duration_ms)}</span>
                          </div>
                          <p className="mt-1 text-muted-foreground">{step.output_summary}</p>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
