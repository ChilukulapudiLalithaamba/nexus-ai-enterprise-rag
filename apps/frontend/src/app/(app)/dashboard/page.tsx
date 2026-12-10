"use client";

import Link from "next/link";

import { useAuth } from "@/components/providers/auth-provider";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader, StatCard } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState, Skeleton } from "@/components/ui/states";
import { formatDate } from "@/lib/format";
import { useResource } from "@/lib/hooks";

export default function DashboardPage() {
  const { api, profile, hasPermission } = useAuth();

  const overview = useResource(
    async () => {
      const [documents, jobs, conversations, readiness] = await Promise.all([
        api.listDocuments({ page: 1, size: 100 }),
        api.listJobs(),
        api.listConversations(),
        api.readiness(),
      ]);
      return { documents, jobs, conversations, readiness };
    },
    { key: "dashboard" },
  );

  if (overview.loading) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-8 w-64" />
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, index) => (
            <Skeleton key={index} className="h-24" />
          ))}
        </div>
        <Skeleton className="h-64" />
      </div>
    );
  }

  if (overview.error) {
    return <ErrorState message={overview.error} onRetry={overview.reload} />;
  }

  const { documents, jobs, conversations, readiness } = overview.data!;
  const indexedChunks = documents.items.reduce((total, item) => total + item.chunk_count, 0);
  const failedJobs = jobs.filter((job) => job.state === "failed").length;
  const indexedDocuments = documents.items.filter((item) => item.status === "indexed").length;
  const recent = documents.items.slice(0, 5);

  return (
    <div className="space-y-6">
      <PageHeader
        title={`Welcome, ${profile?.user.full_name.split(" ")[0] ?? "there"}`}
        description={`Workspace "${profile?.workspace?.name ?? "none"}" in ${profile?.organization.name ?? "your organization"}. All figures below are live from the API.`}
        actions={
          <Link
            href="/documents"
            className="inline-flex h-10 items-center rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground hover:opacity-90"
          >
            Upload a document
          </Link>
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Documents"
          value={documents.total}
          hint={`${indexedDocuments} indexed in the latest page`}
        />
        <StatCard
          label="Indexed chunks"
          value={indexedChunks}
          hint="Sum over the latest 100 documents"
        />
        <StatCard label="Conversations" value={conversations.length} hint="Recent in this workspace" />
        <StatCard
          label="Failed ingestion jobs"
          value={failedJobs}
          hint="From the 10 most recent jobs"
          tone={failedJobs > 0 ? "warning" : "default"}
        />
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>Recent documents</CardTitle>
              <CardDescription>The five newest uploads in this workspace</CardDescription>
            </div>
            <Link href="/documents" className="text-xs font-medium text-primary hover:underline">
              View all
            </Link>
          </CardHeader>
          <CardContent className="p-0">
            {recent.length === 0 ? (
              <EmptyState
                title="No documents yet"
                description="Upload a PDF, DOCX, TXT, MD, CSV or HTML file to build your knowledge base."
                action={
                  <Link href="/documents" className="text-sm font-medium text-primary hover:underline">
                    Go to upload
                  </Link>
                }
              />
            ) : (
              <ul className="divide-y divide-border">
                {recent.map((document) => (
                  <li key={document.id} className="flex items-center justify-between gap-3 px-5 py-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{document.title}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {document.filename} · {document.chunk_count} chunks ·{" "}
                        {formatDate(document.created_at)}
                      </p>
                    </div>
                    <StatusBadge status={document.status} />
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <div>
              <CardTitle>System readiness</CardTitle>
              <CardDescription>Live check from /health/ready</CardDescription>
            </div>
            <StatusBadge status={readiness.status} />
          </CardHeader>
          <CardContent className="space-y-2">
            {Object.entries(readiness.checks).map(([name, check]) => (
              <div key={name} className="flex items-center justify-between text-xs">
                <span className="text-muted-foreground">{name.replace(/_/g, " ")}</span>
                <Badge variant={check.status === "up" ? "success" : "destructive"}>
                  {check.status}
                </Badge>
              </div>
            ))}
            {!hasPermission("audit:read") ? (
              <p className="pt-2 text-[11px] text-muted-foreground">
                Your role cannot view the audit trail or run evaluations.
              </p>
            ) : (
              <Link href="/health" className="block pt-2 text-xs font-medium text-primary hover:underline">
                Open system health
              </Link>
            )}
          </CardContent>
        </Card>
      </div>

      {documents.total === 0 ? (
        <Card>
          <CardContent className="pt-5">
            <LoadingState label="Getting started" rows={2} />
            <p className="mt-2 text-center text-xs text-muted-foreground">
              Tip: run <code className="font-mono">python scripts/seed_demo.py</code> to create a demo
              workspace with three indexed documents.
            </p>
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
