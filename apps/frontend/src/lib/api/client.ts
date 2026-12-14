/** Thin typed client for the NEXUS AI API. */

import { clearSession, getRefreshToken, saveTokens } from "@/lib/api/session";

import type {
  AuditEventRead,
  ChatAnswer,
  ComparisonReport,
  ConversationDetail,
  ConversationRead,
  DocumentDetail,
  DocumentRead,
  EvalDataset,
  EvalReport,
  EvalRunRead,
  InvitationRead,
  AgentExecution,
  AgentTraceStep,
  Approval,
  ApprovalPolicy,
  FeedbackSummary,
  HealthResponse,
  IngestionJobRead,
  MeResponse,
  MemberRead,
  OrganizationSummary,
  WorkspaceSummary,
  Page,
  ReadinessResponse,
  RegisterResponse,
  Role,
  SearchResponse,
  TokenPair,
  UploadAccepted,
} from "./types";

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, "") ?? "http://127.0.0.1:8000/api/v1";

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly details: Record<string, unknown> | null;

  constructor(
    message: string,
    options: { code?: string; status?: number; details?: Record<string, unknown> | null } = {},
  ) {
    super(message);
    this.name = "ApiError";
    this.code = options.code ?? "request_failed";
    this.status = options.status ?? 0;
    this.details = options.details ?? null;
  }
}

interface Envelope<T> {
  success: boolean;
  data?: T;
  error?: { code: string; message: string; details?: Record<string, unknown> | null };
  meta?: { request_id?: string };
}

export interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "DELETE" | "PUT";
  body?: unknown;
  formData?: FormData;
  token?: string | null;
  workspaceId?: string | null;
  signal?: AbortSignal;
  retryOnAuthFailure?: boolean;
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.workspaceId) headers["X-Workspace-ID"] = options.workspaceId;
  if (options.body !== undefined) headers["Content-Type"] = "application/json";

  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      method: options.method ?? "GET",
      headers,
      body: options.formData ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
      signal: options.signal,
      cache: "no-store",
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError("Cannot reach the API. Is the backend running?", {
      code: "network_error",
    });
  }

  if (
    response.status === 401 &&
    options.retryOnAuthFailure !== false &&
    !path.startsWith("/auth/refresh") &&
    !path.startsWith("/auth/login")
  ) {
    const refreshToken = getRefreshToken();
    if (refreshToken) {
      try {
        const refreshed = await apiRequest<TokenPair>("/auth/refresh", {
          method: "POST",
          body: { refresh_token: refreshToken },
          retryOnAuthFailure: false,
        });
        saveTokens(refreshed);
        return apiRequest<T>(path, {
          ...options,
          token: refreshed.access_token,
          retryOnAuthFailure: false,
        });
      } catch {
        clearSession();
      }
    }
  }

  if (response.status === 204) return undefined as T;

  const text = await response.text();
  let payload: Envelope<T> | null = null;
  if (text) {
    try {
      payload = JSON.parse(text) as Envelope<T>;
    } catch {
      throw new ApiError("The API returned an invalid response.", {
        code: "invalid_response",
        status: response.status,
      });
    }
  }

  if (!response.ok || payload?.success === false) {
    const error = payload?.error;
    const validationDetails = error?.details as
      | { problems?: Array<{ message?: string; location?: unknown[] }> }
      | null
      | undefined;
    const problemMessage = validationDetails?.problems
      ?.map((problem) => problem.message)
      .filter(Boolean)
      .join("; ");
    throw new ApiError(problemMessage || error?.message || "The request failed.", {
      code: error?.code ?? "http_error",
      status: response.status,
      details: error?.details ?? null,
    });
  }

  if (payload === null) return undefined as T;
  // Probe endpoints (/health, /health/live) answer without the envelope.
  if (!("data" in payload) && !("success" in payload)) return payload as unknown as T;
  return payload.data as T;
}

/** Client used by the UI; the token is injected by the auth provider. */
export function createApiClient(getToken: () => string | null, getWorkspace: () => string | null) {
  return {
    register: (body: {
      email: string;
      password: string;
      full_name: string;
      organization_name: string;
      workspace_name: string;
    }) => apiRequest<RegisterResponse>("/auth/register", { method: "POST", body }),

    login: (email: string, password: string) =>
      apiRequest<TokenPair>("/auth/login", { method: "POST", body: { email, password } }),

    me: () => apiRequest<MeResponse>("/auth/me", { token: getToken(), workspaceId: getWorkspace() }),

    changePassword: (current_password: string, new_password: string) =>
      apiRequest<void>("/auth/change-password", {
        method: "POST",
        body: { current_password, new_password },
        token: getToken(),
      }),

    listDocuments: (params: { page?: number; size?: number; search?: string } = {}) => {
      const query = new URLSearchParams();
      query.set("page", String(params.page ?? 1));
      query.set("size", String(params.size ?? 20));
      if (params.search) query.set("search", params.search);
      return apiRequest<Page<DocumentRead>>(`/documents?${query.toString()}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      });
    },

    uploadDocument: (file: File, title?: string) => {
      const form = new FormData();
      form.append("file", file);
      if (title) form.append("title", title);
      return apiRequest<UploadAccepted>("/documents", {
        method: "POST",
        formData: form,
        token: getToken(),
        workspaceId: getWorkspace(),
      });
    },

    deleteDocument: (id: string) =>
      apiRequest<void>(`/documents/${id}`, {
        method: "DELETE",
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    getDocument: (id: string) =>
      apiRequest<DocumentDetail>(`/documents/${id}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    /** Download the original file. The endpoint returns the raw bytes, not an envelope. */
    downloadDocument: async (id: string, filename: string) => {
      const headers: Record<string, string> = {};
      const token = getToken();
      if (token) headers.Authorization = `Bearer ${token}`;
      const workspace = getWorkspace();
      if (workspace) headers["X-Workspace-ID"] = workspace;
      const response = await fetch(`${API_BASE_URL}/documents/${id}/download`, { headers });
      if (!response.ok) {
        throw new ApiError("The file could not be downloaded.", { status: response.status });
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = filename;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    },

    listDocumentChunks: (id: string, limit = 50) =>
      apiRequest<Array<Record<string, unknown>>>(`/documents/${id}/chunks?limit=${limit}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    restoreDocumentVersion: (id: string, version: number) =>
      apiRequest<import("./types").DocumentVersionRead>(
        `/documents/${id}/versions/${version}/restore`,
        { method: "POST", token: getToken(), workspaceId: getWorkspace() },
      ),

    reindexDocument: (id: string) =>
      apiRequest<{ job: IngestionJobRead; accepted: boolean; message: string }>(
        `/documents/${id}/reindex`,
        { method: "POST", token: getToken(), workspaceId: getWorkspace() },
      ),

    listJobs: () =>
      apiRequest<IngestionJobRead[]>("/ingestion/jobs?limit=10", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    search: (query: string, topK = 5) =>
      apiRequest<SearchResponse>("/search", {
        method: "POST",
        body: { query, top_k: topK, strategy: "hybrid" },
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    ask: (question: string, conversationId?: string) =>
      apiRequest<ChatAnswer>("/chat/query", {
        method: "POST",
        body: {
          question,
          conversation_id: conversationId ?? null,
          top_k: 6,
          strategy: "hybrid",
          use_history: true,
        },
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listConversations: () =>
      apiRequest<ConversationRead[]>("/chat/conversations", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    getConversation: (id: string) =>
      apiRequest<ConversationDetail>(`/chat/conversations/${id}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    createConversation: () =>
      apiRequest<ConversationRead>("/chat/conversations", {
        method: "POST",
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    renameConversation: (id: string, title: string) =>
      apiRequest<ConversationRead>(`/chat/conversations/${id}`, {
        method: "PATCH",
        body: { title },
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    deleteConversation: (id: string) =>
      apiRequest<void>(`/chat/conversations/${id}`, {
        method: "DELETE",
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    submitMessageFeedback: (messageId: string, rating: "helpful" | "not_helpful", comment?: string) =>
      apiRequest<{ recorded: boolean }>(`/chat/messages/${messageId}/feedback`, {
        method: "POST",
        body: { rating, comment: comment ?? null },
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listMembers: () =>
      apiRequest<MemberRead[]>("/team/members", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    inviteMember: (body: {
      email: string;
      full_name: string;
      role: Role;
      password?: string;
    }) =>
      apiRequest<MemberRead>("/team/members", {
        method: "POST",
        body,
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    updateMemberRole: (organizationId: string, userId: string, role: Role) =>
      apiRequest<{ updated: boolean }>(`/organizations/${organizationId}/members/${userId}`, {
        method: "PATCH",
        body: { role },
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    removeMember: (organizationId: string, userId: string) =>
      apiRequest<void>(`/organizations/${organizationId}/members/${userId}`, {
        method: "DELETE",
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listInvitations: () =>
      apiRequest<InvitationRead[]>("/invitations", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    createInvitation: (body: {
      organization_id?: string;
      workspace_id?: string | null;
      email: string;
      role: Role;
      expires_in_days?: number;
    }) =>
      apiRequest<InvitationRead>("/invitations", {
        method: "POST",
        body,
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    revokeInvitation: (id: string) =>
      apiRequest<void>(`/invitations/${id}/revoke`, {
        method: "POST",
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listAuditEvents: (size = 20) =>
      apiRequest<Page<AuditEventRead>>(`/audit/events?page=1&size=${size}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listEvaluationDatasets: () =>
      apiRequest<string[]>("/evaluation/datasets", { token: getToken(), workspaceId: getWorkspace() }),

    getEvaluationDataset: (name: string) =>
      apiRequest<EvalDataset>(`/evaluation/datasets/${name}`, { token: getToken(), workspaceId: getWorkspace() }),

    listEvaluationRuns: () =>
      apiRequest<Page<EvalRunRead>>("/evaluation/runs?page=1&size=10", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    getEvaluationRun: (id: string) =>
      apiRequest<EvalReport>(`/evaluation/runs/${id}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    runEvaluation: (body: { dataset_name: string; top_k?: number; strategy?: string; include_answer_quality?: boolean }) =>
      apiRequest<EvalReport>("/evaluation/runs", {
        method: "POST",
        body,
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    compareEvaluation: (body: { dataset_name: string; top_k?: number; strategies?: string[] }) =>
      apiRequest<ComparisonReport>("/evaluation/compare", {
        method: "POST",
        body,
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    getEvaluationMetrics: () =>
      apiRequest<Record<string, unknown>>("/evaluation/metrics", { token: getToken(), workspaceId: getWorkspace() }),

    evaluateAgentRun: (executionId: string) =>
      apiRequest<Record<string, unknown>>(`/evaluation/agent-runs/${executionId}`, {
        method: "POST",
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listOrganizations: () =>
      apiRequest<OrganizationSummary[]>("/organizations", { token: getToken(), workspaceId: getWorkspace() }),

    createWorkspace: (body: { organization_id: string; name: string; description?: string | null }) =>
      apiRequest<WorkspaceSummary>("/workspaces", {
        method: "POST",
        body,
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    updateWorkspace: (id: string, body: { name?: string; description?: string | null }) =>
      apiRequest<WorkspaceSummary>(`/workspaces/${id}`, {
        method: "PATCH",
        body,
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    archiveWorkspace: (id: string) =>
      apiRequest<void>(`/workspaces/${id}/archive`, {
        method: "POST",
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listWorkspaces: (organizationId?: string) => {
      const query = organizationId ? `?organization_id=${organizationId}` : "";
      return apiRequest<WorkspaceSummary[]>(`/workspaces${query}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      });
    },

    refreshTokens: (refreshToken: string) =>
      apiRequest<TokenPair>("/auth/refresh", { method: "POST", body: { refresh_token: refreshToken } }),

    forgotPassword: (email: string) =>
      apiRequest<{ message: string; reset_token?: string | null; token?: string | null; expires_in?: number | null }>(
        "/auth/forgot-password",
        { method: "POST", body: { email } },
      ),

    resetPassword: (token: string, newPassword: string) =>
      apiRequest<void>("/auth/reset-password", {
        method: "POST",
        body: { token, reset_token: token, new_password: newPassword },
      }),

    acceptInvitation: (token: string, fullName?: string, password?: string) =>
      apiRequest<{ membership: Record<string, unknown> }>("/invitations/accept", {
        method: "POST",
        body: { token, full_name: fullName, password },
      }),

    logoutAll: () =>
      apiRequest<{ revoked_tokens: number }>("/auth/logout-all", {
        method: "POST",
        token: getToken(),
      }),

    runResearch: (body: {
      question: string;
      conversation_id?: string | null;
      top_k?: number;
      strategy?: string;
      max_subtasks?: number;
    }) =>
      apiRequest<AgentExecution>("/agents/research", {
        method: "POST",
        body: {
          question: body.question,
          conversation_id: body.conversation_id ?? null,
          top_k: body.top_k ?? 6,
          strategy: body.strategy ?? "hybrid",
          max_subtasks: body.max_subtasks ?? 4,
        },
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listAgentExecutions: (limit = 30) =>
      apiRequest<AgentExecution[]>(`/agents/executions?limit=${limit}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    getAgentExecution: (id: string) =>
      apiRequest<AgentExecution>(`/agents/executions/${id}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    cancelAgentExecution: (id: string) =>
      apiRequest<AgentExecution>(`/agents/executions/${id}/cancel`, {
        method: "POST",
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    getAgentTrace: (id: string) =>
      apiRequest<AgentTraceStep[]>(`/agents/executions/${id}/trace`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    getApprovalPolicy: () =>
      apiRequest<ApprovalPolicy>("/agents/approval-policy", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    updateApprovalPolicy: (body: ApprovalPolicy) =>
      apiRequest<ApprovalPolicy>("/agents/approval-policy", {
        method: "PUT",
        body,
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listApprovals: (status?: string) => {
      const query = status ? `?status=${status}` : "";
      return apiRequest<Approval[]>(`/approvals${query}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      });
    },

    getApproval: (id: string) =>
      apiRequest<Approval>(`/approvals/${id}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    decideApproval: (id: string, decision: "approve" | "reject" | "revise", note?: string) =>
      apiRequest<AgentExecution>(`/approvals/${id}/${decision === "revise" ? "revise" : decision === "reject" ? "reject" : "approve"}`, {
        method: "POST",
        body: { note: note ?? null },
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    submitFeedback: (body: {
      target_type: "rag_answer" | "agent_execution" | "message";
      target_id?: string | null;
      rating: string;
      note?: string | null;
    }) =>
      apiRequest<{ id: string }>("/feedback", {
        method: "POST",
        body,
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    feedbackSummary: () =>
      apiRequest<FeedbackSummary>("/feedback/summary", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    observabilityHealth: () => apiRequest<Record<string, unknown>>("/observability/health"),

    observabilityMetrics: () =>
      apiRequest<Record<string, unknown>>("/observability/metrics", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    observabilityTimeseries: (params?: { metric?: string; bucket?: string; since?: string; until?: string }) => {
      const query = new URLSearchParams();
      if (params?.metric) query.set("metric", params.metric);
      if (params?.bucket) query.set("bucket", params.bucket);
      if (params?.since) query.set("since", params.since);
      if (params?.until) query.set("until", params.until);
      return apiRequest<Record<string, unknown>[]>(`/observability/metrics/timeseries?${query.toString()}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      });
    },

    observabilityTraces: (params?: { page?: number; size?: number; service?: string; operation?: string; status?: string; trace_id?: string; request_id?: string; correlation_id?: string; error_category?: string }) => {
      const query = new URLSearchParams();
      query.set("page", String(params?.page ?? 1));
      query.set("size", String(params?.size ?? 20));
      if (params?.service) query.set("service", params.service);
      if (params?.operation) query.set("operation", params.operation);
      if (params?.status) query.set("status", params.status);
      if (params?.trace_id) query.set("trace_id", params.trace_id);
      if (params?.request_id) query.set("request_id", params.request_id);
      if (params?.correlation_id) query.set("correlation_id", params.correlation_id);
      if (params?.error_category) query.set("error_category", params.error_category);
      return apiRequest<Record<string, unknown>>(`/observability/traces?${query.toString()}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      });
    },

    observabilityTraceDetail: (traceId: string) =>
      apiRequest<Record<string, unknown>>(`/observability/traces/${traceId}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    observabilityErrors: (params?: { page?: number; size?: number; category?: string }) => {
      const query = new URLSearchParams();
      query.set("page", String(params?.page ?? 1));
      query.set("size", String(params?.size ?? 20));
      if (params?.category) query.set("category", params.category);
      return apiRequest<Record<string, unknown>>(`/observability/errors?${query.toString()}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      });
    },

    observabilityAlerts: (params?: { page?: number; size?: number; severity?: string; status?: string }) => {
      const query = new URLSearchParams();
      query.set("page", String(params?.page ?? 1));
      query.set("size", String(params?.size ?? 20));
      if (params?.severity) query.set("severity", params.severity);
      if (params?.status) query.set("status", params.status);
      return apiRequest<Record<string, unknown>>(`/observability/alerts?${query.toString()}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      });
    },

    observabilitySummary: () =>
      apiRequest<Record<string, unknown>>("/observability/summary", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    health: () => apiRequest<HealthResponse>("/health"),
    readiness: () => apiRequest<ReadinessResponse>("/health/ready"),
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
