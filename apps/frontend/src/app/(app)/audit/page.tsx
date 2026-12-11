"use client";

import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { formatDate } from "@/lib/format";
import { useResource } from "@/lib/hooks";

export default function AuditPage() {
  const { api } = useAuth();
  const events = useResource(() => api.listAuditEvents(50), { key: "audit-events" });

  return (
    <div className="space-y-6">
      <PageHeader
        title="Activity and audit"
        description="Append-only audit events for this workspace. Values come from the API."
      />

      <Card>
        <CardHeader>
          <CardTitle>Audit events</CardTitle>
          <CardDescription>{events.data ? `${events.data.total} event(s)` : "Loading"}</CardDescription>
        </CardHeader>
        <CardContent className="p-0">
          {events.loading ? (
            <LoadingState />
          ) : events.error ? (
            <div className="p-5">
              <ErrorState message={events.error} onRetry={events.reload} />
            </div>
          ) : events.data && events.data.items.length === 0 ? (
            <EmptyState title="No audit events" description="Activity will appear here as actions are performed." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th className="px-5 py-2 font-medium">Action</th>
                    <th className="px-3 py-2 font-medium">Actor</th>
                    <th className="px-3 py-2 font-medium">Resource</th>
                    <th className="px-3 py-2 font-medium">Outcome</th>
                    <th className="px-3 py-2 font-medium">When</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {events.data?.items.map((event) => (
                    <tr key={event.id} className="hover:bg-muted/30">
                      <td className="px-5 py-3 font-medium">{event.action}</td>
                      <td className="px-3 py-3 text-muted-foreground">{event.actor_email ?? "—"}</td>
                      <td className="px-3 py-3 text-muted-foreground">
                        {event.resource_type}
                        {event.resource_id ? ` · ${event.resource_id.slice(0, 8)}` : ""}
                      </td>
                      <td className="px-3 py-3">
                        <Badge variant={event.outcome === "success" ? "success" : "secondary"}>
                          {event.outcome}
                        </Badge>
                      </td>
                      <td className="whitespace-nowrap px-3 py-3 text-muted-foreground">
                        {formatDate(event.created_at)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
