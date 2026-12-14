"use client";

import Link from "next/link";
import { useRef, useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field, Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { formatBytes, formatDate } from "@/lib/format";
import { errorMessage, useResource } from "@/lib/hooks";

const PAGE_SIZE = 10;

export default function DocumentsPage() {
  const { api, hasPermission } = useAuth();
  const { push } = useToast();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");
  const [title, setTitle] = useState("");
  const [uploading, setUploading] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);

  const documents = useResource(
    () => api.listDocuments({ page, size: PAGE_SIZE, search: query || undefined }),
    { key: `${page}:${query}` },
  );

  const onUpload = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const file = fileInputRef.current?.files?.[0];
    if (!file) {
      push({ title: "Choose a file first", variant: "error" });
      return;
    }
    setUploading(true);
    try {
      const result = await api.uploadDocument(file, title || undefined);
      if (result.duplicate) {
        push({
          title: "Duplicate document",
          description: "An identical file already exists in this workspace.",
          variant: "info",
        });
      } else {
        push({
          title: "Document uploaded",
          description: `${result.document.title} · ${result.document.chunk_count} chunks indexed`,
          variant: "success",
        });
      }
      setTitle("");
      if (fileInputRef.current) fileInputRef.current.value = "";
      await documents.reload();
    } catch (caught) {
      push({ title: "Upload failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setUploading(false);
    }
  };

  const onDelete = async (id: string, name: string) => {
    if (!window.confirm(`Delete "${name}"? It disappears from search immediately.`)) return;
    setBusyId(id);
    try {
      await api.deleteDocument(id);
      push({ title: "Document deleted", variant: "success" });
      await documents.reload();
    } catch (caught) {
      push({ title: "Delete failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusyId(null);
    }
  };

  const onReindex = async (id: string) => {
    setBusyId(id);
    try {
      const result = await api.reindexDocument(id);
      push({
        title: "Re-index queued",
        description: `Job state: ${result.job.state}`,
        variant: result.job.state === "failed" ? "error" : "success",
      });
      await documents.reload();
    } catch (caught) {
      push({ title: "Re-index failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setBusyId(null);
    }
  };

  const canUpload = hasPermission("document:create");
  const canDelete = hasPermission("document:delete");
  const canIngest = hasPermission("document:ingest");

  return (
    <div className="space-y-6">
      <PageHeader
        title="Documents"
        description="Upload and manage the files in this workspace. Every file is validated, hashed and indexed before it can be searched."
      />

      {canUpload ? (
        <Card>
          <CardHeader>
            <CardTitle>Upload a document</CardTitle>
            <CardDescription>
              PDF, DOCX, TXT, MD, CSV or HTML · up to 25 MB · duplicates are detected by SHA-256
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={onUpload} className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex-1">
                <Field label="File" htmlFor="file">
                  <input
                    id="file"
                    ref={fileInputRef}
                    type="file"
                    accept=".pdf,.docx,.txt,.md,.markdown,.csv,.html,.htm"
                    className="w-full rounded-md border border-input bg-card px-3 py-2 text-sm file:mr-3 file:rounded file:border-0 file:bg-muted file:px-2 file:py-1 file:text-xs"
                  />
                </Field>
              </div>
              <div className="sm:w-64">
                <Field label="Title (optional)" htmlFor="title">
                  <Input
                    id="title"
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                    placeholder="Retention policy"
                  />
                </Field>
              </div>
              <Button type="submit" loading={uploading} className="sm:mb-0">
                Upload and index
              </Button>
            </form>
          </CardContent>
        </Card>
      ) : (
        <Card>
          <CardContent className="pt-5 text-xs text-muted-foreground">
            Your role cannot upload documents. Ask an administrator to upgrade your role.
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>Workspace documents</CardTitle>
            <CardDescription>
              {documents.data ? `${documents.data.total} document(s)` : "Loading"}
            </CardDescription>
          </div>
          <form
            className="flex items-center gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              setPage(1);
              setQuery(search.trim());
            }}
          >
            <Input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search title or filename"
              className="h-9 w-56"
              aria-label="Search documents"
            />
            <Button type="submit" variant="outline" size="sm">
              Search
            </Button>
          </form>
        </CardHeader>
        <CardContent className="p-0">
          {documents.loading ? (
            <LoadingState />
          ) : documents.error ? (
            <div className="p-5">
              <ErrorState message={documents.error} onRetry={documents.reload} />
            </div>
          ) : documents.data && documents.data.items.length === 0 ? (
            <EmptyState
              title="No documents"
              description={
                query
                  ? "No document matches this search."
                  : "Upload your first document to start building the knowledge base."
              }
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="border-y border-border bg-muted/40 text-[11px] uppercase tracking-wide text-muted-foreground">
                  <tr>
                    <th className="px-5 py-2 font-medium">Document</th>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 font-medium">Chunks</th>
                    <th className="px-3 py-2 font-medium">Size</th>
                    <th className="px-3 py-2 font-medium">Uploaded</th>
                    <th className="px-5 py-2 text-right font-medium">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border">
                  {documents.data?.items.map((document) => (
                    <tr key={document.id} className="hover:bg-muted/30">
                      <td className="max-w-[280px] px-5 py-3">
                        <Link
                          href={`/documents/${document.id}`}
                          className="block truncate font-medium hover:text-primary hover:underline"
                        >
                          {document.title}
                        </Link>
                        <p className="truncate text-[11px] text-muted-foreground">
                          {document.filename} · v{document.current_version}
                        </p>
                      </td>
                      <td className="px-3 py-3">
                        <StatusBadge status={document.status} />
                      </td>
                      <td className="px-3 py-3 tabular-nums">{document.chunk_count}</td>
                      <td className="px-3 py-3 text-muted-foreground">
                        {formatBytes(document.size_bytes)}
                      </td>
                      <td className="whitespace-nowrap px-3 py-3 text-muted-foreground">
                        {formatDate(document.created_at)}
                      </td>
                      <td className="px-5 py-3 text-right">
                        <div className="flex justify-end gap-1">
                          <Button
                            variant="ghost"
                            size="sm"
                            onClick={() => {
                              void api.downloadDocument(document.id, document.filename).catch((caught) => {
                                push({ title: "Download failed", description: errorMessage(caught), variant: "error" });
                              });
                            }}
                          >
                            Download
                          </Button>
                          {canIngest ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() => onReindex(document.id)}
                              loading={busyId === document.id}
                            >
                              Re-index
                            </Button>
                          ) : null}
                          {canDelete ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              className="text-destructive"
                              onClick={() => onDelete(document.id, document.title)}
                              loading={busyId === document.id}
                            >
                              Delete
                            </Button>
                          ) : null}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
        {documents.data && documents.data.pages > 1 ? (
          <div className="flex items-center justify-between border-t border-border px-5 py-3 text-xs">
            <span className="text-muted-foreground">
              Page {documents.data.page} of {documents.data.pages}
            </span>
            <div className="flex gap-2">
              <Button
                variant="outline"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((current) => Math.max(1, current - 1))}
              >
                Previous
              </Button>
              <Button
                variant="outline"
                size="sm"
                disabled={page >= documents.data.pages}
                onClick={() => setPage((current) => current + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        ) : null}
      </Card>

      <p className="text-[11px] text-muted-foreground">
        Supported types are validated by extension and file signature. Scanned PDFs need OCR, which is
        disabled by default. <Badge variant="outline">hashed with SHA-256</Badge>
      </p>
    </div>
  );
}
