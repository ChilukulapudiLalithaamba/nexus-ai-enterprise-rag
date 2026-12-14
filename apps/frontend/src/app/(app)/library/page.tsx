"use client";

import Link from "next/link";
import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import { formatBytes, formatDate } from "@/lib/format";
import { useResource } from "@/lib/hooks";

export default function LibraryPage() {
  const { api, profile, hasPermission } = useAuth();
  const [search, setSearch] = useState("");
  const [query, setQuery] = useState("");

  const documents = useResource(
    () => api.listDocuments({ page: 1, size: 100, search: query || undefined }),
    { key: query },
  );

  return (
    <div className="space-y-6">
      <PageHeader
        title="Knowledge library"
        description={`Everything indexed in "${profile?.workspace?.name ?? "this workspace"}". Retrieval only sees documents from this workspace.`}
        actions={
          <Link href="/chat">
            <Button variant="outline" size="sm">
              Ask a question
            </Button>
          </Link>
        }
      />

      <div className="flex flex-wrap items-center gap-2">
        <form
          className="flex items-center gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            setQuery(search.trim());
          }}
        >
          <Input
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Filter the library"
            className="h-9 w-64"
            aria-label="Filter the library"
          />
          <Button type="submit" variant="outline" size="sm">
            Filter
          </Button>
        </form>
        {documents.data ? (
          <Badge variant="secondary">{documents.data.total} document(s)</Badge>
        ) : null}
        {hasPermission("evaluation:run") ? (
          <Link href="/settings" className="text-xs text-muted-foreground hover:text-foreground">
            Manage workspace settings
          </Link>
        ) : null}
      </div>

      {documents.loading ? (
        <LoadingState />
      ) : documents.error ? (
        <ErrorState message={documents.error} onRetry={documents.reload} />
      ) : documents.data && documents.data.items.length === 0 ? (
        <Card>
          <CardContent className="pt-5">
            <EmptyState
              title="The library is empty"
              description="Upload documents to make them searchable and citable in answers."
              action={
                <Link href="/documents" className="text-sm font-medium text-primary hover:underline">
                  Upload a document
                </Link>
              }
            />
          </CardContent>
        </Card>
      ) : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {documents.data?.items.map((document) => (
            <Card key={document.id} className="flex flex-col">
              <CardHeader className="flex-row items-start justify-between gap-2">
                <div className="min-w-0">
                  <CardTitle className="truncate">
                    <Link href={`/documents/${document.id}`} className="hover:text-primary hover:underline">
                      {document.title}
                    </Link>
                  </CardTitle>
                  <CardDescription className="truncate">{document.filename}</CardDescription>
                </div>
                <StatusBadge status={document.status} />
              </CardHeader>
              <CardContent className="mt-auto space-y-2 text-[11px] text-muted-foreground">
                <div className="flex items-center justify-between">
                  <span>Chunks</span>
                  <span className="font-medium text-foreground tabular-nums">{document.chunk_count}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Size</span>
                  <span>{formatBytes(document.size_bytes)}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Version</span>
                  <span>v{document.current_version}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span>Added</span>
                  <span>{formatDate(document.created_at)}</span>
                </div>
                <p className="truncate font-mono text-[10px] text-muted-foreground/80">
                  sha256 {document.sha256.slice(0, 16)}…
                </p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <p className="text-[11px] text-muted-foreground">
        Library cards show metadata only; text is never rendered outside the chat citation panel.
      </p>
    </div>
  );
}
