"use client";

import { useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/providers/auth-provider";
import { useToast } from "@/components/providers/toast-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Markdown } from "@/components/ui/markdown";
import { Textarea } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/page-header";
import { EmptyState, ErrorState, LoadingState } from "@/components/ui/states";
import type { Citation, ConversationRead } from "@/lib/api/types";
import { formatDate, formatMs } from "@/lib/format";
import { errorMessage, useResource } from "@/lib/hooks";

interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  grounded?: boolean;
  insufficient?: boolean;
  confidence?: number;
  citations?: Citation[];
  latency?: number;
  provider?: string;
  feedback?: "helpful" | "not_helpful" | null;
}

const SUGGESTED_PROMPTS = [
  "Summarize the key points in the latest documents.",
  "What changed between the two policy versions?",
  "Which sources support this requirement?",
];

export default function ChatPage() {
  const { api } = useAuth();
  const { push } = useToast();
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [search, setSearch] = useState("");
  const [renamingId, setRenamingId] = useState<string | null>(null);
  const [renameValue, setRenameValue] = useState("");
  const bottomRef = useRef<HTMLDivElement>(null);

  const conversations = useResource(() => api.listConversations(), { key: "conversations" });

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length, asking]);

  const filteredConversations = (conversations.data ?? []).filter((conversation) =>
    conversation.title.toLowerCase().includes(search.trim().toLowerCase()),
  );

  const openConversation = async (conversation: ConversationRead) => {
    try {
      const detail = await api.getConversation(conversation.id);
      setConversationId(conversation.id);
      setMessages(
        detail.messages.map((message) => ({
          id: message.id,
          role: message.role === "user" ? "user" : "assistant",
          content: message.content,
          citations: message.citations ?? [],
          grounded: message.role === "assistant" ? (message.citations ?? []).length > 0 : undefined,
        })),
      );
    } catch (caught) {
      push({ title: "Could not open conversation", description: errorMessage(caught), variant: "error" });
    }
  };

  const startNew = () => {
    setConversationId(null);
    setMessages([]);
    setQuestion("");
  };

  const ask = async (event?: React.FormEvent<HTMLFormElement>) => {
    event?.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;
    const userMessage: ChatMessage = {
      id: `local-${Date.now()}`,
      role: "user",
      content: trimmed,
    };
    setMessages((current) => [...current, userMessage]);
    setQuestion("");
    setAsking(true);
    try {
      const answer = await api.ask(trimmed, conversationId ?? undefined);
      setConversationId(answer.conversation_id);
      setMessages((current) => [
        ...current,
        {
          id: answer.message_id,
          role: "assistant",
          content: answer.answer,
          grounded: answer.grounded,
          insufficient: answer.insufficient_context,
          confidence: answer.confidence,
          citations: answer.citations,
          latency: answer.latency_ms,
          provider: answer.provider,
        },
      ]);
      if (!answer.grounded) {
        push({
          title: answer.insufficient_context ? "Not enough evidence" : "Answer not grounded",
          description: "The platform declined to guess. Check the sources panel.",
          variant: "info",
        });
      }
      await conversations.reload();
    } catch (caught) {
      push({ title: "Question failed", description: errorMessage(caught), variant: "error" });
    } finally {
      setAsking(false);
    }
  };

  const renameConversation = async (conversation: ConversationRead) => {
    const title = renameValue.trim();
    if (!title) return;
    try {
      await api.renameConversation(conversation.id, title);
      setRenamingId(null);
      setRenameValue("");
      await conversations.reload();
    } catch (caught) {
      push({ title: "Rename failed", description: errorMessage(caught), variant: "error" });
    }
  };

  const deleteConversation = async (conversation: ConversationRead) => {
    if (!window.confirm(`Delete "${conversation.title}"?`)) return;
    try {
      await api.deleteConversation(conversation.id);
      if (conversationId === conversation.id) startNew();
      await conversations.reload();
    } catch (caught) {
      push({ title: "Delete failed", description: errorMessage(caught), variant: "error" });
    }
  };

  const sendFeedback = async (message: ChatMessage, rating: "helpful" | "not_helpful") => {
    try {
      await api.submitMessageFeedback(message.id, rating);
      setMessages((current) =>
        current.map((item) => (item.id === message.id ? { ...item, feedback: rating } : item)),
      );
    } catch (caught) {
      push({ title: "Feedback failed", description: errorMessage(caught), variant: "error" });
    }
  };

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI chat workspace"
        description="Answers use only documents from this workspace, and every claim carries a citation. If the sources do not cover the question, the answer says so."
        actions={
          <Button variant="outline" size="sm" onClick={startNew}>
            New conversation
          </Button>
        }
      />

      <div className="grid gap-4 lg:grid-cols-[280px_1fr]">
        <Card className="hidden lg:block">
          <CardHeader>
            <CardTitle>Conversations</CardTitle>
            <CardDescription>Recent in this workspace</CardDescription>
          </CardHeader>
          <CardContent className="space-y-2 p-2">
            <input
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Search conversations"
              aria-label="Search conversations"
              className="h-9 w-full rounded-md border border-input bg-card px-3 text-xs"
            />
            <div className="max-h-[460px] space-y-1 overflow-y-auto">
              {conversations.loading ? (
                <LoadingState rows={2} />
              ) : conversations.error ? (
                <p className="p-2 text-xs text-destructive">{conversations.error}</p>
              ) : filteredConversations.length === 0 ? (
                <p className="p-2 text-xs text-muted-foreground">No conversations found.</p>
              ) : (
                filteredConversations.map((conversation) => (
                  <div key={conversation.id} className="rounded-md px-2 py-2 hover:bg-muted">
                    {renamingId === conversation.id ? (
                      <div className="flex gap-1">
                        <input
                          value={renameValue}
                          onChange={(event) => setRenameValue(event.target.value)}
                          className="h-7 flex-1 rounded border border-input bg-card px-2 text-xs"
                          aria-label="New conversation title"
                        />
                        <Button size="sm" variant="outline" onClick={() => void renameConversation(conversation)}>
                          Save
                        </Button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => void openConversation(conversation)}
                        className={`w-full text-left text-xs ${conversationId === conversation.id ? "font-medium" : ""}`}
                      >
                        <span className="line-clamp-2">{conversation.title}</span>
                        <span className="mt-0.5 block text-[10px] text-muted-foreground">
                          {formatDate(conversation.updated_at)}
                        </span>
                      </button>
                    )}
                    <div className="mt-1 flex gap-2 text-[10px]">
                      <button
                        type="button"
                        className="text-muted-foreground hover:text-foreground"
                        onClick={() => {
                          setRenamingId(conversation.id);
                          setRenameValue(conversation.title);
                        }}
                      >
                        Rename
                      </button>
                      <button
                        type="button"
                        className="text-destructive"
                        onClick={() => void deleteConversation(conversation)}
                      >
                        Delete
                      </button>
                    </div>
                  </div>
                ))
              )}
            </div>
          </CardContent>
        </Card>

        <Card className="flex min-h-[560px] flex-col">
          <CardContent className="flex-1 space-y-4 overflow-y-auto p-5">
            {messages.length === 0 ? (
              <EmptyState
                title="Ask your first question"
                description="Example: “How long are customer documents retained?” Answers come with quotes from your documents."
                action={
                  <div className="flex flex-wrap justify-center gap-2">
                    {SUGGESTED_PROMPTS.map((prompt) => (
                      <button
                        key={prompt}
                        type="button"
                        className="rounded-full border border-border px-3 py-1 text-xs text-muted-foreground hover:bg-muted"
                        onClick={() => setQuestion(prompt)}
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                }
              />
            ) : (
              messages.map((message) => (
                <div key={message.id} className="space-y-2">
                  <div className="flex items-center gap-2">
                    <Badge variant={message.role === "user" ? "secondary" : "default"}>
                      {message.role === "user" ? "You" : "NEXUS AI"}
                    </Badge>
                    {message.role === "assistant" ? (
                      <>
                        <Badge variant={message.grounded ? "success" : "warning"}>
                          {message.insufficient ? "insufficient evidence" : message.grounded ? "grounded" : "not grounded"}
                        </Badge>
                        {typeof message.confidence === "number" ? (
                          <span className="text-[10px] text-muted-foreground">
                            confidence {Math.round(message.confidence * 100)}%
                          </span>
                        ) : null}
                      </>
                    ) : null}
                  </div>
                  {message.role === "assistant" ? (
                    <Markdown content={message.content} />
                  ) : (
                    <p className="whitespace-pre-wrap text-sm">{message.content}</p>
                  )}
                  {message.citations && message.citations.length > 0 ? (
                    <ul className="space-y-2">
                      {message.citations.map((citation) => (
                        <li
                          key={`${message.id}-${citation.chunk_id}`}
                          className="rounded-md border border-border bg-muted/40 p-3"
                        >
                          <div className="flex flex-wrap items-center gap-2 text-[11px] text-muted-foreground">
                            <span className="font-medium text-foreground">{citation.document_title}</span>
                            {citation.page_number ? <span>page {citation.page_number}</span> : null}
                            <span>chunk #{citation.ordinal + 1}</span>
                            <span>score {citation.score.toFixed(3)}</span>
                          </div>
                          <p className="mt-1 text-xs italic">“{citation.quote}”</p>
                        </li>
                      ))}
                    </ul>
                  ) : null}
                  {message.role === "assistant" ? (
                    <div className="flex items-center gap-3 text-[10px] text-muted-foreground">
                      {message.provider ? <span>{message.provider}</span> : null}
                      {message.latency ? <span>{formatMs(message.latency)}</span> : null}
                      {message.feedback ? (
                        <span>Feedback: {message.feedback.replace("_", " ")}</span>
                      ) : (
                        <span className="flex gap-2">
                          <button type="button" onClick={() => void sendFeedback(message, "helpful")}>
                            Helpful
                          </button>
                          <button type="button" onClick={() => void sendFeedback(message, "not_helpful")}>
                            Not helpful
                          </button>
                        </span>
                      )}
                    </div>
                  ) : null}
                </div>
              ))
            )}
            {asking ? (
              <div className="flex items-center gap-2 text-xs text-muted-foreground">
                <span className="h-3 w-3 animate-spin rounded-full border-2 border-current border-t-transparent" />
                Retrieving sources and composing an answer…
              </div>
            ) : null}
            <div ref={bottomRef} />
          </CardContent>

          <form onSubmit={ask} className="border-t border-border p-3">
            <div className="flex items-end gap-2">
              <Textarea
                value={question}
                onChange={(event) => setQuestion(event.target.value)}
                placeholder="Ask about the documents in this workspace…"
                rows={2}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey) {
                    event.preventDefault();
                    void ask();
                  }
                }}
                aria-label="Question"
              />
              <Button type="submit" loading={asking} disabled={!question.trim()}>
                Send
              </Button>
            </div>
            <p className="mt-1 text-[10px] text-muted-foreground">
              Enter sends · Shift+Enter adds a line · answers are not legal or compliance advice
            </p>
          </form>
        </Card>
      </div>

      {conversations.error ? (
        <ErrorState message={conversations.error} onRetry={conversations.reload} />
      ) : null}
    </div>
  );
}
