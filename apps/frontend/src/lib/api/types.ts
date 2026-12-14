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

export interface DocumentVersionRead {
  id: string;
  document_id: string;
  version: number;
  size_bytes: number;
  sha256: string;
  content_type: string;
  storage_key: string;
  created_at: string;
  ingested_at: string | null;
  parent_version_id: string | null;
  is_current: boolean;
  parser_version: string | null;
  processing_duration_ms: number | null;
  extracted_metadata: Record<string, unknown>;
}

export interface DocumentDetail {
  document: DocumentRead;
  versions: DocumentVersionRead[];
}

export interface InvitationRead {
  id: string;
  organization_id: string;
  workspace_id: string | null;
  email: string;
  role: Role;
  status: string;
  expires_at: string;
  created_at: string;
  token?: string | null;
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
  error_message?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  created_at: string;
}

export interface EvalCase {
  id: string;
  question: string;
  expected_answer?: string | null;
  relevant_document_titles?: string[];
  tags?: string[];
}

export interface EvalDataset {
  name: string;
  description?: string | null;
  version: string;
  cases: EvalCase[];
}

export interface MetricResult {
  name: string;
  value: number;
  k?: number | null;
  description?: string | null;
}

export interface EvalReport {
  run: EvalRunRead;
  metrics: MetricResult[];
  per_case: Array<Record<string, unknown>>;
  summary: string;
}

export interface StrategyComparison {
  name: string;
  label: string;
  rerank_requested: boolean;
  multi_query_requested: boolean;
  reranked_results: boolean;
  metrics: Record<string, number>;
  latency_ms: Record<string, number>;
  candidate_counts: Record<string, number>;
  cases_without_relevance: number;
  warnings: string[];
  per_case: Array<Record<string, unknown>>;
}

export interface ComparisonReport {
  run_id: string | null;
  dataset_name: string;
  dataset_version: string;
  top_k: number;
  generated_at: string;
  case_count: number;
  strategies: StrategyComparison[];
  best_by_metric: Record<string, string>;
  summary: string;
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

export interface OrganizationSummary {
  id: string;
  name: string;
  slug: string;
}

export interface WorkspaceSummary {
  id: string;
  organization_id: string;
  name: string;
  slug: string;
  description?: string | null;
}

export interface AgentExecution {
  id: string;
  thread_id: string;
  status: string;
  question: string;
  risk_level: string;
  action_type: string;
  mode?: string | null;
  plan: Array<Record<string, unknown>>;
  result?: {
    answer: string;
    status: string;
    plan: Array<Record<string, unknown>>;
    mode: string;
    claims: Array<Record<string, unknown>>;
    citations: Array<Record<string, unknown>>;
    evidence: Array<Record<string, unknown>>;
    contradictions: Array<Record<string, unknown>>;
    gaps: string[];
    verification_status: string;
    verification_issues: string[];
    confidence: number;
    review_required: boolean;
    approval?: Record<string, unknown> | null;
  } | null;
  error?: string | null;
  approval_id?: string | null;
  step_count: number;
  model_calls: number;
  retrieval_calls: number;
  trace_steps: number;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
}

export interface AgentTraceStep {
  step: number;
  node: string;
  agent: string;
  status: string;
  started_at: string;
  ended_at?: string | null;
  duration_ms: number;
  input_summary: string;
  output_summary: string;
  retrieval_refs: string[];
  model?: string | null;
  tokens_estimate: number;
  retries: number;
  error_category?: string | null;
}

export interface Approval {
  id: string;
  execution_id: string;
  status: string;
  action_type: string;
  risk_level: string;
  reason: string;
  plan: Array<Record<string, unknown>>;
  evidence: Array<Record<string, unknown>>;
  proposed_answer: string;
  citations: Array<Record<string, unknown>>;
  requested_by?: string | null;
  requested_at: string;
  expires_at?: string | null;
  decided_at?: string | null;
  reviewer_id?: string | null;
  reviewer_email?: string | null;
  decision_note?: string | null;
}

export interface ApprovalPolicy {
  enabled: boolean;
  risk_levels: string[];
  action_types: string[];
  required_roles: string[];
  expires_after_minutes: number;
}

export interface FeedbackSummary {
  total: number;
  by_rating: Record<string, number>;
  by_target_type: Record<string, number>;
}
