"use client";

import { useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";

import { errorMessage } from "@/lib/hooks";
import type { SearchResult } from "@/lib/api/types";

export default function SearchPage() {
  const { api } = useAuth();
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<SearchResult[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searched, setSearched] = useState(false);

  const runSearch = async () => {
    const trimmed = query.trim();
    if (!trimmed) return;
    setLoading(true);
    setError(null);
    try {
      const response = await api.search(trimmed, 10);
      setResults(response.results);
      setSearched(true);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Global search"
        description="Search the knowledge available in this workspace."
      />

      <Card>
        <CardContent className="pt-5">
          <form
            className="flex gap-2"
            onSubmit={(event) => {
              event.preventDefault();
              void runSearch();
            }}
          >
            <Input
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search documents, policies, procedures…"
              aria-label="Search query"
            />
            <Button type="submit" loading={loading} disabled={!query.trim()}>
              Search
            </Button>
          </form>
        </CardContent>
      </Card>

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={() => void runSearch()} />
      ) : searched && results.length === 0 ? (
        <EmptyState title="No results" description="No matching sources were found." />
      ) : results.length > 0 ? (
        <div className="space-y-3">
          {results.map((result) => (
            <Card key={result.chunk_id}>
              <CardHeader>
                <CardTitle className="truncate">{result.document_title}</CardTitle>
                <CardDescription>
                  chunk #{result.ordinal + 1}
                  {result.page_number ? ` · page ${result.page_number}` : ""}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-2">
                <p className="text-sm">{result.content}</p>
                <div className="flex items-center gap-2 text-[11px] text-muted-foreground">
                  <Badge variant="secondary">score {result.score.toFixed(3)}</Badge>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      ) : null}
    </div>
  );
}
