/** Types mirroring the v1 API contracts (packages/contracts/nexus_contracts). */

export type Role = "super_admin" | "org_admin" | "workspace_admin" | "member" | "viewer";
export type DocumentStatus = "uploaded" | "processing" | "indexed" | "failed";
export type IngestionState = "pending" | "running" | "succeeded" | "failed";

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface UserRead {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_verified: boolean;
  created_at: string;
  last_login_at: string | null;
}

export interface OrganizationRead {
  id: string;
  name: string;
  slug: string;
  created_at: string;
}

export interface WorkspaceRead {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description: string | null;
  created_at: string;
}

export interface MembershipRead {
  id: string;
  user_id: string;
  organization_id: string;
  workspace_id: string | null;
  role: Role;
  created_at: string;
}

export interface MeResponse {
  user: UserRead;
  organization: OrganizationRead;
  workspace: WorkspaceRead | null;
  membership: MembershipRead;
  permissions: string[];
}

export interface RegisterResponse {
  user: UserRead;
  organization: OrganizationRead;
  workspace: WorkspaceRead | null;
  tokens: TokenPair;
}

export interface Page<T> {
  items: T[];
  page: number;
  size: number;
  total: number;
  pages: number;
}

export interface DocumentRead {
  id: string;
  workspace_id: string;
  uploaded_by: string | null;
  filename: string;
  title: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  status: DocumentStatus;
  current_version: number;
  chunk_count: number;
  doc_metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface IngestionJobRead {
  id: string;
  document_id: string;
  document_version_id: string;
  workspace_id: string;
  state: IngestionState;
  attempts: number;
  max_attempts: number;
  error_message: string | null;
  stats: Record<string, unknown>;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface UploadAccepted {
  document: DocumentRead;
  ingestion_job_id: string | null;
  duplicate: boolean;
}

export interface Citation {
  chunk_id: string;
  document_id: string;
  document_title: string;
  page_number: number | null;
  ordinal: number;
  quote: string;
  score: number;
}

export interface ChatAnswer {
  conversation_id: string;
  message_id: string;
  answer: string;
  grounded: boolean;
  insufficient_context: boolean;
  citations: Citation[];
  confidence: number;
  model: string;
  provider: string;
  latency_ms: number;
  usage: Record<string, number>;
  context_chunks: number;
}

export interface ConversationRead {
  id: string;
  workspace_id: string;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface MessageRead {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system";
  content: string;
  citations: Citation[];
  created_at: string;
}

export interface ConversationDetail {
  conversation: ConversationRead;
  messages: MessageRead[];
}

export interface MemberRead {
  user: UserRead;
  membership: MembershipRead;
}

export interface AuditEventRead {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  actor_id: string | null;
  actor_email: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  ip_address: string | null;
  request_id: string | null;
  detail: Record<string, unknown>;
  created_at: string;
}

export interface SearchResult {
  chunk_id: string;
  document_id: string;
  document_title: string;
  content: string;
  score: number;
  ordinal: number;
  page_number: number | null;
  metadata: Record<string, unknown>;
}

export interface SearchResponse {
  query: string;
  strategy: string;
  results: SearchResult[];
  latency_ms: number;
  stats: Record<string, unknown>;
}

export interface EvalRunRead {
  id: string;
  workspace_id: string;
  dataset_name: string;
  dataset_version: string;
  status: string;
  top_k: number;
  strategy: string;
  metrics: Record<string, number | string>;
  case_count: number;
  created_at: string;
}

export interface HealthResponse {
  status: string;
  app: string;
  version: string;
  environment: string;
  uptime_seconds: number;
  components: Record<string, unknown>;
  orchestrator: { mode: string; langgraph_installed: boolean };
}

export interface ReadinessResponse {
  status: string;
  checks: Record<string, { status: string; latency_ms?: number; provider?: string; error?: string }>;
  version: string;
}
