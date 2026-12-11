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
import { formatDate } from "@/lib/format";
import { errorMessage, useResource } from "@/lib/hooks";


export default function ApprovalsPage() {
  const { api, hasPermission } = useAuth();
  const { push } = useToast();
  const [statusFilter, setStatusFilter] = useState<string>("pending");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  const approvals = useResource(
    () => api.listApprovals(statusFilter === "all" ? undefined : statusFilter),
    { key: statusFilter },
  );

  const selected = approvals.data?.find((item) => item.id === selectedId) ?? null;

  const decide = async (decision: "approve" | "reject" | "revise") => {
    if (!selected) return;
    setBusy(true);
    try {
      await api.decideApproval(selected.id, decision, note || undefined);
      push({ title: `Approval ${decision}d`, variant: "success" });
      setNote("");
      await approvals.reload();
    } catch (caught) {
      push({ title: "Decision failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Approval center"
        description="Review paused agent workflows. Approve, reject or request a revision."
        actions={
          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value)}
            className="h-9 rounded-md border border-input bg-card px-2 text-sm"
            aria-label="Approval status"
          >
            <option value="pending">Pending</option>
            <option value="approved">Approved</option>
            <option value="rejected">Rejected</option>
            <option value="revision_requested">Revision requested</option>
            <option value="expired">Expired</option>
            <option value="all">All</option>
          </select>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[320px_1fr]">
        <Card>
          <CardHeader>
            <CardTitle>Approvals</CardTitle>
            <CardDescription>{approvals.data ? `${approvals.data.length} item(s)` : "Loading"}</CardDescription>
          </CardHeader>
          <CardContent className="max-h-[520px] space-y-1 overflow-y-auto p-2">
            {approvals.loading ? (
              <LoadingState rows={3} />
            ) : approvals.error ? (
              <ErrorState message={approvals.error} onRetry={approvals.reload} />
            ) : approvals.data && approvals.data.length === 0 ? (
              <EmptyState title="No approvals" description="No approval requests match this filter." />
            ) : (
              approvals.data?.map((approval) => (
                <button
                  key={approval.id}
                  type="button"
                  onClick={() => setSelectedId(approval.id)}
                  className={`w-full rounded-md px-2 py-2 text-left text-xs hover:bg-muted ${
                    selectedId === approval.id ? "bg-muted font-medium" : ""
                  }`}
                >
                  <span className="line-clamp-2">{approval.reason}</span>
                  <span className="mt-0.5 flex items-center gap-2 text-[10px] text-muted-foreground">
                    <Badge variant="secondary">{approval.status}</Badge>
                    {formatDate(approval.requested_at)}
                  </span>
                </button>
              ))
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Approval detail</CardTitle>
            <CardDescription>
              {selected ? `${selected.risk_level} risk · ${selected.action_type}` : "Select an approval"}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            {!selected ? (
              <EmptyState title="No approval selected" description="Choose an approval from the list." />
            ) : (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge>{selected.status}</Badge>
                  <Badge variant="outline">{selected.risk_level} risk</Badge>
                  {selected.expires_at ? (
                    <span className="text-[11px] text-muted-foreground">
                      Expires {formatDate(selected.expires_at)}
                    </span>
                  ) : null}
                </div>
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Proposed answer
                  </h3>
                  <p className="mt-1 whitespace-pre-wrap text-sm">{selected.proposed_answer}</p>
                </div>
                {selected.citations.length > 0 ? (
                  <div>
                    <h3 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Citations
                    </h3>
                    <ul className="mt-1 space-y-1 text-xs text-muted-foreground">
                      {selected.citations.map((citation, index) => (
                        <li key={index}>{String(citation.document_title ?? citation)}</li>
                      ))}
                    </ul>
                  </div>
                ) : null}
                {hasPermission("approval:decide") && selected.status === "pending" ? (
                  <div className="space-y-3">
                    <Textarea
                      value={note}
                      onChange={(event) => setNote(event.target.value)}
                      placeholder="Optional review note"
                      rows={3}
                      aria-label="Review note"
                    />
                    <div className="flex gap-2">
                      <Button loading={busy} onClick={() => void decide("approve")}>
                        Approve
                      </Button>
                      <Button variant="outline" loading={busy} onClick={() => void decide("revise")}>
                        Request revision
                      </Button>
                      <Button variant="destructive" loading={busy} onClick={() => void decide("reject")}>
                        Reject
                      </Button>
                    </div>
                  </div>
                ) : null}
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
