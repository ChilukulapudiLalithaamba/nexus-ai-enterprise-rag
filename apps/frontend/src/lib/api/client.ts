/** Thin typed client for the NEXUS AI API. */

import type {
  AuditEventRead,
  ChatAnswer,
  ConversationDetail,
  ConversationRead,
  DocumentRead,
  EvalRunRead,
  HealthResponse,
  IngestionJobRead,
  MeResponse,
  MemberRead,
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
  method?: "GET" | "POST" | "PATCH" | "DELETE";
  body?: unknown;
  formData?: FormData;
  token?: string | null;
  workspaceId?: string | null;
  signal?: AbortSignal;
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

    listAuditEvents: (size = 20) =>
      apiRequest<Page<AuditEventRead>>(`/audit/events?page=1&size=${size}`, {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    listEvaluationRuns: () =>
      apiRequest<Page<EvalRunRead>>("/evaluation/runs?page=1&size=10", {
        token: getToken(),
        workspaceId: getWorkspace(),
      }),

    health: () => apiRequest<HealthResponse>("/health"),
    readiness: () => apiRequest<ReadinessResponse>("/health/ready"),
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
