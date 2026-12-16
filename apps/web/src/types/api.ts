export type UserRole = "admin" | "analyst" | "viewer";

export interface UserProfile {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserProfile;
}

export interface SecurityEvent {
  id: string;
  external_event_id: string;
  source: string;
  agent_id: string | null;
  agent_name: string | null;
  rule_id: string;
  rule_level: number;
  rule_description: string;
  src_ip: string | null;
  dst_ip: string | null;
  username: string | null;
  event_category: string | null;
  occurred_at: string;
  ingested_at: string;
}

export interface Incident {
  id: string;
  title: string;
  summary: string | null;
  status: "open" | "investigating" | "pending_approval" | "contained" | "closed";
  severity: "low" | "medium" | "high" | "critical";
  risk_score: number;
  confidence_score: number;
  first_seen_at: string;
  last_seen_at: string;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface IncidentDetail extends Incident {
  latest_investigation_id?: string | null;
  event_count: number;
  events: SecurityEvent[];
}

export interface AgentRun {
  id: string;
  agent_name: string;
  step_order: number;
  input_summary?: { soc_references?: Array<{ id: string; title: string; url: string }> };
  output_payload?: { summary?: string };
  status: string;
  duration_ms: number | null;
  started_at: string;
  completed_at: string | null;
}

export interface EvidenceRecord {
  id: string;
  investigation_id: string;
  event_id: string | null;
  evidence_type: string;
  description: string;
  artifact_data: Record<string, unknown>;
  created_at: string;
}

export interface AttackTechnique {
  id: string;
  tactic: string;
  technique_id: string;
  technique_name: string;
  confidence: number;
  evidence_ids: string[];
  rationale: string;
}

export interface ResponseAction {
  id: string;
  incident_id: string;
  investigation_id: string;
  action_type: string;
  priority: string;
  description: string;
  operational_risk: string;
  approval_status: "pending" | "approved" | "rejected" | "executed" | "failed";
  approved_by: string | null;
  approval_comment: string | null;
  approved_at: string | null;
}

export interface InvestigationDetail {
  id: string;
  incident_id: string;
  status: string;
  executive_summary: string | null;
  limitations: string[];
  evidence_sufficient: boolean;
  agent_runs: AgentRun[];
  evidence: EvidenceRecord[];
  attack_techniques: AttackTechnique[];
  response_actions: ResponseAction[];
}

export interface TimelineEntry {
  timestamp: string;
  entry_type: "event" | "agent_run" | "approval" | "automation";
  title: string;
  details: Record<string, unknown>;
}

export interface TimelineResponse {
  incident_id: string;
  items: TimelineEntry[];
  attack_techniques: AttackTechnique[];
}

export interface AutomationStatus {
  configured: boolean;
  recent_runs_total?: number;
  recent_runs_failed?: number;
  recent_runs_succeeded?: number;
  state?: 'not_configured' | 'configured_and_failing' | 'configured_and_succeeding' | 'configured_no_runs';
  reason: string;
}

export interface AgentStatus {
  agent_name: string;
  last_status: string | null;
  last_run_at: string | null;
  duration_ms: number | null;
  run_count: number;
}

export interface AutomationRun {
  id: string;
  incident_id: string;
  workflow_name: string;
  idempotency_key: string;
  status: string;
  triggered_at: string;
  completed_at: string | null;
  response_status?: number | null;
  error_message?: string | null;
}

export interface DashboardSummary {
  open_incidents: number;
  critical_count: number;
  events_24h: number;
  pending_approvals: number;
  mitre_top_tactics: Array<{ tactic: string; count: number }>;
  severity_distribution: Record<string, number>;
}

export interface AssistantSource {
  title: string;
  url?: string;
  reference_id?: string;
}

export interface AssistantResponse {
  answer: string;
  sources: AssistantSource[];
}

export type ReportLanguage = "en" | "ar" | "bilingual";
export type ReportFormat = "pdf" | "docx";
export type ReportScope = "executive" | "technical" | "full";
export type ReportSeverity = "low" | "medium" | "high" | "critical";

export interface ReportRequest {
  incident_ids?: string[];
  start_date?: string | null;
  end_date?: string | null;
  severities?: ReportSeverity[];
  sources?: string[];
  scope?: ReportScope;
  language?: ReportLanguage;
  format?: ReportFormat;
  title?: string | null;
}

export interface ReportSummary {
  incidents: number;
  events: number;
  critical: number;
  high: number;
  medium: number;
  low: number;
  open_incidents: number;
  avg_risk_score: number;
  log_sources: string[];
  top_source_ips: Array<{ ip: string; count: number }>;
  top_rules: Array<{ rule_id: string; description: string; count: number }>;
  techniques: number;
  response_actions: number;
  approved_actions: number;
}

export interface ReportIncident {
  id: string;
  title: string;
  severity: ReportSeverity;
  status: string;
  risk_score: number;
  confidence_score: number;
  first_seen_at: string;
  last_seen_at: string;
  summary: string | null;
  event_count: number;
  source_ips: string[];
  techniques: string[];
}

export interface ReportTimelineItem {
  occurred_at: string;
  rule_id: string;
  rule_level: number;
  description: string;
  source: string;
  src_ip: string | null;
  username: string | null;
  event_category: string | null;
  incident_id: string | null;
  incident_title: string | null;
}

export interface ReportTechnique {
  incident_id: string;
  tactic: string;
  technique_id: string;
  technique_name: string;
  confidence: number;
}

export interface ReportPreview {
  report_id: string;
  generated_at: string;
  title: string;
  scope: ReportScope;
  language: ReportLanguage;
  period_start: string;
  period_end: string;
  summary: ReportSummary;
  incidents: ReportIncident[];
  timeline: ReportTimelineItem[];
  techniques: ReportTechnique[];
  events_truncated: boolean;
}

export type SeverityLevel = "info" | "low" | "medium" | "high" | "critical";

export interface NotificationItem {
  id: string;
  user_id: string;
  type: string;
  severity: SeverityLevel | string;
  title: string;
  message: string;
  resource_type: string | null;
  resource_id: string | null;
  incident_id: string | null;
  channels: string[];
  is_read: boolean;
  read_at: string | null;
  created_at: string;
  link?: string | null;
}

export interface NotificationListResponse {
  items: NotificationItem[];
  total: number;
  unread_count: number;
}

export interface NotificationPreferences {
  user_id: string;
  in_app_enabled: boolean;
  incident_alerts: boolean;
  approval_alerts: boolean;
  report_ready: boolean;
  updated_at: string;
}

export interface SearchResultItem {
  type: "incident" | "event" | "investigation" | "technique" | string;
  id: string;
  title: string;
  subtitle: string;
  url: string;
}

export interface SearchResponse {
  query: string;
  total: number;
  incidents: Array<Record<string, unknown>>;
  events: Array<Record<string, unknown>>;
  investigations: Array<Record<string, unknown>>;
  techniques: Array<Record<string, unknown>>;
  results: SearchResultItem[];
}

export interface TelemetryStatus {
  status: string;
  posture: "secure" | "elevated" | "critical" | string;
  event_rate: number;
  events_per_second: number;
  events_last_minute: number;
  events_last_hour: number;
  events_last_24h: number;
  open_incidents: number;
  critical_incidents: number;
  high_incidents: number;
  active_investigations: number;
  last_event_at: string | null;
  last_updated: string;
  db: string;
}

export interface SessionInfo {
  id: string;
  user_id: string;
  issued_at: string;
  expires_at: string;
  revoked_at: string | null;
  ip_address: string | null;
  user_agent: string | null;
  current: boolean;
}

export interface SessionListResponse {
  items: SessionInfo[];
  total: number;
}

export interface ApiTokenInfo {
  id: string;
  user_id: string;
  name: string;
  prefix: string;
  created_at: string;
  expires_at: string | null;
  last_used_at: string | null;
  revoked_at: string | null;
}

export interface ApiTokenCreated extends ApiTokenInfo {
  token: string;
}

export interface ApiTokenListResponse {
  items: ApiTokenInfo[];
  total: number;
}

export interface AdminUser {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface AdminUserListResponse {
  items: AdminUser[];
  total: number;
}

export interface AuditLogItem {
  id: string;
  actor_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  details: Record<string, unknown>;
  ip_address: string | null;
  created_at: string;
}

export interface AuditLogListResponse {
  items: AuditLogItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface AccountExportResponse {
  exported_at: string;
  user: AdminUser;
  sessions: SessionInfo[];
  api_tokens: ApiTokenInfo[];
  notification_preferences: Record<string, unknown>;
  notifications: Array<Record<string, unknown>>;
  audit_logs: Array<Record<string, unknown>>;
}

export interface MasAgentMeta {
  role: string;
  title: string;
  description: string;
  output_schema: string;
}

export interface MasStatus {
  configured: boolean;
  provider: string;
  model: string;
  base_url: string | null;
  version: string;
  max_tokens: number;
  live: boolean;
  available_models: string[];
  fallback_provider: string | null;
  fallback_model: string | null;
  fallback_models: string[];
  fallback_configured: boolean;
  fallback_live: boolean;
  agents: MasAgentMeta[];
  error: string | null;
}

export interface MasTimelineItem {
  time: string;
  event_ids: string[];
  description: string;
}

export interface MasTechnique {
  technique_id: string;
  technique_name: string;
  tactic: string;
  evidence_event_ids: string[];
  rationale: string;
}

export interface MasValidationTest {
  name: string;
  description: string;
  event_ids: string[];
}

export interface MasAction {
  action_type: string;
  priority: "low" | "medium" | "high" | "immediate";
  description: string;
  requires_approval: boolean;
  event_ids: string[];
}

export interface MasAgentOutputs {
  telemetry_forensics?: {
    agent: string;
    summary: string;
    key_findings: string[];
    timeline: MasTimelineItem[];
    indicators: string[];
    cited_event_ids: string[];
  };
  threat_intel_mitre?: {
    agent: string;
    summary: string;
    techniques: MasTechnique[];
    cited_event_ids: string[];
  };
  offensive_pentest?: {
    agent: string;
    summary: string;
    attack_paths: string[];
    validation_tests: MasValidationTest[];
    risk_rating: string;
    cited_event_ids: string[];
  };
  lead_soc_commander?: {
    agent: string;
    summary: string;
    verdict: string;
    severity: string;
    prioritized_actions: MasAction[];
    cited_event_ids: string[];
    confidence: number;
  };
}

export interface MasRunResult {
  provider: string;
  model: string;
  language: string;
  agent_order: string[];
  agents: MasAgentOutputs;
  verdict: string;
  severity: string;
  summary: string;
  confidence: number;
  prioritized_actions: MasAction[];
  techniques: MasTechnique[];
  cited_event_ids: string[];
  usage: { input_tokens: number; output_tokens: number };
  messages: Array<Record<string, unknown>>;
}

export interface MasRunSummary {
  id: string;
  user_id: string | null;
  incident_id: string | null;
  status: string;
  language: string;
  model: string;
  query: string;
  verdict: string | null;
  severity: string | null;
  total_input_tokens: number;
  total_output_tokens: number;
  error_message: string | null;
  created_at: string;
  completed_at: string | null;
}

export interface MasRun extends MasRunSummary {
  input_events: Array<Record<string, unknown>>;
  result: MasRunResult | null;
}

export interface MasRunListResponse {
  items: MasRunSummary[];
  total: number;
  limit: number;
  offset: number;
}

export interface MasModelsResponse {
  models: Array<Record<string, unknown>>;
}

export interface MasTelemetryEventInput {
  id: string;
  description: string;
  timestamp?: string;
  source?: string;
  rule_id?: string;
  rule_level?: number;
  src_ip?: string;
  username?: string;
  event_category?: string;
}

export interface MasRunRequest {
  incident_id?: string;
  events?: MasTelemetryEventInput[];
  query?: string;
  language?: "auto" | "en" | "ar";
  model?: string;
}
