"use client";

import { useParams } from "next/navigation";

import { useAuth } from "@/components/providers/auth-provider";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { formatBytes, formatDate } from "@/lib/format";
import { useResource } from "@/lib/hooks";

export default function DocumentDetailPage() {
  const { api } = useAuth();
  const params = useParams<{ id: string }>();
  const id = params.id;

  const document = useResource(() => api.getDocument(id), { key: id });
  const chunks = useResource(() => api.listDocumentChunks(id), { key: `${id}-chunks` });

  if (document.loading) {
    return (
      <div className="space-y-4">
        <LoadingState rows={4} />
      </div>
    );
  }

  if (document.error || !document.data) {
    return <ErrorState message={document.error ?? "Document not found"} onRetry={document.reload} />;
  }

  const doc = document.data;

  return (
    <div className="space-y-6">
      <PageHeader title={doc.title} description={doc.filename} />

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Metadata</CardTitle>
            <CardDescription>Document information from the API</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Status</span>
              <StatusBadge status={doc.status} />
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Type</span>
              <span>{doc.mime_type}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Size</span>
              <span>{formatBytes(doc.size_bytes)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Version</span>
              <span>v{doc.current_version}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Chunks</span>
              <span>{doc.chunk_count}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">Uploaded</span>
              <span>{formatDate(doc.created_at)}</span>
            </div>
            <div className="flex items-center justify-between">
              <span className="text-muted-foreground">SHA-256</span>
              <span className="font-mono text-xs">{doc.sha256.slice(0, 16)}…</span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Chunks</CardTitle>
            <CardDescription>Indexed chunks returned by the API</CardDescription>
          </CardHeader>
          <CardContent>
            {chunks.loading ? (
              <LoadingState rows={3} />
            ) : chunks.error ? (
              <ErrorState message={chunks.error} onRetry={chunks.reload} />
            ) : chunks.data && chunks.data.length === 0 ? (
              <EmptyState title="No chunks" description="This document has not been indexed yet." />
            ) : (
              <ul className="space-y-2">
                {chunks.data?.map((chunk, index) => (
                  <li key={index} className="rounded-md border border-border bg-muted/30 p-3 text-xs">
                    <div className="mb-1 flex items-center gap-2">
                      <Badge variant="outline">#{index + 1}</Badge>
                      {typeof chunk.page_number === "number" ? (
                        <span className="text-muted-foreground">page {chunk.page_number}</span>
                      ) : null}
                    </div>
                    <p className="line-clamp-4">{String(chunk.content ?? "")}</p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
