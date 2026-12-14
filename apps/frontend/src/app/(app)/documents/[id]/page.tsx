"use client";

import { useParams } from "next/navigation";
import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { formatBytes, formatDate } from "@/lib/format";
import { errorMessage, useResource } from "@/lib/hooks";

export default function DocumentDetailPage() {
  const { api, hasPermission } = useAuth();
  const { push } = useToast();
  const params = useParams<{ id: string }>();
  const id = params.id;
  const [busy, setBusy] = useState(false);

  const document = useResource(() => api.getDocument(id), { key: id });
  const chunks = useResource(() => api.listDocumentChunks(id), { key: `${id}-chunks` });

  const canIngest = hasPermission("document:ingest");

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

  const detail = document.data;
  const doc = detail.document;
  const versions = detail.versions;

  const download = async () => {
    setBusy(true);
    try {
      await api.downloadDocument(doc.id, doc.filename);
    } catch (caught) {
      push({ title: "Download failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusy(false);
    }
  };

  const restore = async (version: number) => {
    setBusy(true);
    try {
      await api.restoreDocumentVersion(doc.id, version);
      push({ title: `Version ${version} restored`, variant: "success" });
      await document.reload();
      await chunks.reload();
    } catch (caught) {
      push({ title: "Restore failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={doc.title}
        description={doc.filename}
        actions={
          <Button variant="outline" loading={busy} onClick={() => void download()}>
            Download original
          </Button>
        }
      />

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
            <CardTitle>Versions</CardTitle>
            <CardDescription>Every stored version of this document</CardDescription>
          </CardHeader>
          <CardContent className="p-0">
            {versions.length === 0 ? (
              <EmptyState title="No versions" description="This document has no stored version." />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="border-y border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
                    <tr>
                      <th className="px-5 py-2 font-medium">Version</th>
                      <th className="px-3 py-2 font-medium">Size</th>
                      <th className="px-3 py-2 font-medium">Created</th>
                      <th className="px-5 py-2 text-right font-medium">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {versions.map((version) => (
                      <tr key={version.id}>
                        <td className="px-5 py-2.5">
                          <span className="font-medium">v{version.version}</span>
                          {version.is_current ? (
                            <Badge variant="success" className="ml-2">
                              current
                            </Badge>
                          ) : null}
                        </td>
                        <td className="px-3 py-2.5 text-xs text-muted-foreground">
                          {formatBytes(version.size_bytes)}
                        </td>
                        <td className="px-3 py-2.5 text-xs text-muted-foreground">
                          {formatDate(version.created_at)}
                        </td>
                        <td className="px-5 py-2.5 text-right">
                          {canIngest && !version.is_current ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              disabled={busy}
                              onClick={() => void restore(version.version)}
                            >
                              Restore
                            </Button>
                          ) : null}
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
  );
}
