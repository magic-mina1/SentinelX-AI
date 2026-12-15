import type {
  AccountExportResponse,
  AdminUser,
  AdminUserListResponse,
  ApiTokenCreated,
  ApiTokenInfo,
  ApiTokenListResponse,
  AssistantResponse,
  AuditLogItem,
  AuditLogListResponse,
  AutomationRun,
  AgentStatus,
  AutomationStatus,
  DashboardSummary,
  Incident,
  IncidentDetail,
  InvestigationDetail,
  LoginResponse,
  MasModelsResponse,
  MasRun,
  MasRunListResponse,
  MasRunRequest,
  MasStatus,
  NotificationItem,
  NotificationListResponse,
  NotificationPreferences,
  ReportPreview,
  ReportRequest,
  ResponseAction,
  SearchResponse,
  SecurityEvent,
  SessionInfo,
  SessionListResponse,
  TelemetryStatus,
  TestAlertResponse,
  TimelineEntry,
  TimelineResponse,
  UserProfile,
  UserRole,
} from "../types/api";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api/v1";
const TOKEN_KEY = "sentinelx_jwt";

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_KEY);
  }
}

async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getToken();
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const errBody = await res.json().catch(() => null);
    const msg = errBody?.error?.message || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export interface DownloadedReport {
  blob: Blob;
  filename: string;
  reportId: string | null;
}

async function apiDownload(path: string, init: RequestInit = {}): Promise<DownloadedReport> {
  const token = getToken();
  const headers = new Headers(init.headers);
  headers.set("Content-Type", "application/json");
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }

  const res = await fetch(`${API_BASE}${path}`, { ...init, headers });
  if (!res.ok) {
    const errBody = await res.json().catch(() => null);
    const msg = errBody?.error?.message || `Request failed (${res.status})`;
    throw new Error(msg);
  }
  const disposition = res.headers.get("Content-Disposition") || "";
  const match = /filename="?([^";]+)"?/i.exec(disposition);
  return {
    blob: await res.blob(),
    filename: match?.[1] || "sentinelx-report",
    reportId: res.headers.get("X-Report-Id"),
  };
}

export const api = {
  login: (email: string, password: string) =>
    apiFetch<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),
  me: () => apiFetch<UserProfile>("/auth/me"),
  logout: () => apiFetch<{ status: string }>("/auth/logout", { method: "POST" }),
  dashboardSummary: (signal?: AbortSignal) =>
    apiFetch<DashboardSummary>("/dashboard/summary", { signal }),
  listEvents: (params = "", signal?: AbortSignal) =>
    apiFetch<{ items: SecurityEvent[]; total: number }>(`/events${params}`, { signal }),
  getEvent: (id: string) => apiFetch<SecurityEvent>(`/events/${id}`),
  listIncidents: (params = "?limit=50", signal?: AbortSignal) =>
    apiFetch<{ items: Incident[]; total: number }>(`/incidents${params}`, { signal }),
  getIncident: (id: string, signal?: AbortSignal) =>
    apiFetch<IncidentDetail>(`/incidents/${id}`, { signal }),
  triggerInvestigation: (incidentId: string) =>
    apiFetch<{ investigation_id: string; status: string; stream_url: string }>(
      `/incidents/${incidentId}/investigate`,
      { method: "POST", body: JSON.stringify({ force_rerun: false }) }
    ),
  getInvestigation: (id: string, signal?: AbortSignal) =>
    apiFetch<InvestigationDetail>(`/investigations/${id}`, { signal }),
  getTimeline: (incidentId: string, signal?: AbortSignal) =>
    apiFetch<TimelineResponse>(`/incidents/${incidentId}/timeline`, { signal }),
  submitApproval: (
    incidentId: string,
    actionId: string,
    decision: "approved" | "rejected",
    comment: string
  ) =>
    apiFetch<ResponseAction>(`/incidents/${incidentId}/approvals`, {
      method: "POST",
      body: JSON.stringify({ action_id: actionId, decision, comment }),
    }),
  closeIncident: (incidentId: string, resolutionNote: string) =>
    apiFetch<Incident>(`/incidents/${incidentId}/close`, {
      method: "POST",
      body: JSON.stringify({ resolution_note: resolutionNote }),
    }),
  listAutomationRuns: (params = "?limit=50", signal?: AbortSignal) =>
    apiFetch<{ items: AutomationRun[]; total: number }>(`/automation/runs${params}`, { signal }),
  automationStatus: (signal?: AbortSignal) =>
    apiFetch<AutomationStatus>("/automation/status", { signal }),
  listResponseActions: (params = "?limit=50", signal?: AbortSignal) =>
    apiFetch<{ items: ResponseAction[]; total: number; page: number; limit: number }>(`/response-actions${params}`, { signal }),
  approveResponseAction: (id: string) =>
    apiFetch<ResponseAction>(`/response-actions/${id}/approve`, {
      method: "PATCH",
      body: JSON.stringify({ comment: "Approved from Response Center" }),
    }),
  rejectResponseAction: (id: string) =>
    apiFetch<ResponseAction>(`/response-actions/${id}/reject`, {
      method: "PATCH",
      body: JSON.stringify({ comment: "Rejected from Response Center" }),
    }),
  agentsStatus: (signal?: AbortSignal) =>
    apiFetch<AgentStatus[]>("/agents/status", { signal }),
  getIncidentTrend: () =>
    apiFetch<{ trend: Array<{ date: string; count: number }> }>("/reports/incidents"),
  getThreatSources: () =>
    apiFetch<{ sources: Array<{ ip: string; count: number }> }>("/reports/sources"),
  exportReport: () =>
    apiFetch<{ report: Record<string, unknown> }>("/reports/export"),
  getReportLogSources: () =>
    apiFetch<{ sources: string[] }>("/reports/log-sources"),
  previewReport: (payload: ReportRequest, signal?: AbortSignal) =>
    apiFetch<ReportPreview>("/reports/preview", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    }),
  downloadReport: (payload: ReportRequest) =>
    apiDownload("/reports/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Global search + live telemetry
  search: (query: string, limit = 8, signal?: AbortSignal) =>
    apiFetch<SearchResponse>(
      `/search?q=${encodeURIComponent(query)}&limit=${limit}`,
      { signal }
    ),
  telemetryStatus: (signal?: AbortSignal) =>
    apiFetch<TelemetryStatus>("/telemetry/status", { signal }),

  // Notifications
  listNotifications: (params = "?limit=50", signal?: AbortSignal) =>
    apiFetch<NotificationListResponse>(`/notifications${params}`, { signal }),
  unreadNotificationCount: (signal?: AbortSignal) =>
    apiFetch<{ unread_count: number }>("/notifications/unread-count", { signal }),
  markNotificationRead: (id: string, isRead = true) =>
    apiFetch<NotificationItem>(`/notifications/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ is_read: isRead }),
    }),
  markAllNotificationsRead: () =>
    apiFetch<{ updated: number }>("/notifications/read-all", { method: "POST" }),
  getNotificationPreferences: () =>
    apiFetch<NotificationPreferences>("/notifications/preferences"),
  updateNotificationPreferences: (
    patch: Partial<
      Pick<
        NotificationPreferences,
        "in_app_enabled" | "incident_alerts" | "approval_alerts" | "report_ready"
      >
    >
  ) =>
    apiFetch<NotificationPreferences>("/notifications/preferences", {
      method: "PATCH",
      body: JSON.stringify(patch),
    }),
  sendTestAlert: (payload: {
    severity?: string;
    title?: string;
    message?: string;
  }) =>
    apiFetch<TestAlertResponse>("/notifications/test-alert", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Account settings
  updateProfile: (payload: { full_name?: string; email?: string }) =>
    apiFetch<UserProfile>("/settings/profile", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  changePassword: (payload: {
    current_password: string;
    new_password: string;
  }) =>
    apiFetch<{ status: string }>("/settings/password", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listSessions: () =>
    apiFetch<SessionListResponse>("/settings/sessions"),
  revokeSession: (id: string) =>
    apiFetch<{ status: string }>(`/settings/sessions/${id}`, { method: "DELETE" }),
  revokeOtherSessions: () =>
    apiFetch<{ revoked: number }>("/settings/sessions/revoke-others", {
      method: "POST",
    }),
  listTokens: () => apiFetch<ApiTokenListResponse>("/settings/tokens"),
  createToken: (payload: { name: string; expires_in_days?: number | null }) =>
    apiFetch<ApiTokenCreated>("/settings/tokens", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  revokeToken: (id: string) =>
    apiFetch<{ status: string }>(`/settings/tokens/${id}`, { method: "DELETE" }),
  exportAccount: () => apiFetch<AccountExportResponse>("/settings/export"),
  listUsers: () => apiFetch<AdminUserListResponse>("/settings/users"),
  createUser: (payload: {
    email: string;
    full_name: string;
    password: string;
    role: UserRole;
  }) =>
    apiFetch<AdminUser>("/settings/users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateUser: (
    id: string,
    payload: {
      full_name?: string;
      role?: UserRole;
      is_active?: boolean;
    }
  ) =>
    apiFetch<AdminUser>(`/settings/users/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  listAuditLogs: (params = "?limit=50") =>
    apiFetch<AuditLogListResponse>(`/audit-logs${params}`),

  // Anthropic four-agent MAS
  masStatus: (signal?: AbortSignal) =>
    apiFetch<MasStatus>("/mas/status", { signal }),
  masModels: () => apiFetch<MasModelsResponse>("/mas/models"),
  listMasRuns: (params = "?limit=20", signal?: AbortSignal) =>
    apiFetch<MasRunListResponse>(`/mas/runs${params}`, { signal }),
  getMasRun: (id: string, signal?: AbortSignal) =>
    apiFetch<MasRun>(`/mas/runs/${id}`, { signal }),
  analyzeMas: (payload: MasRunRequest, signal?: AbortSignal) =>
    apiFetch<MasRun>("/mas/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    }),
};

export type {
  AdminUser,
  ApiTokenInfo,
  AuditLogItem,
  NotificationItem,
  SessionInfo,
};

export const isAssistantEnabled = (): boolean =>
  import.meta.env.VITE_ASSISTANT_ENABLED === "true";

export const assistantApi = {
  ask: async (question: string, signal?: AbortSignal, investigationId?: string | null): Promise<AssistantResponse> => {
    if (!isAssistantEnabled()) {
      throw new Error("Assistant is disabled");
    }
    return apiFetch<AssistantResponse>("/assistant/chat", {
      method: "POST",
      body: JSON.stringify(
        investigationId
          ? { question, investigation_id: investigationId }
          : { question }
      ),
      signal,
    });
  },
};

export async function streamInvestigationEvents(
  investigationId: string,
  onEvent: (eventName: string, data: Record<string, unknown>) => void,
  lastEventId?: string
): Promise<void> {
  const token = getToken();
  const headers: Record<string, string> = token
    ? { Authorization: `Bearer ${token}` }
    : {};
  if (lastEventId) headers["Last-Event-ID"] = lastEventId;
  const res = await fetch(`${API_BASE}/investigations/${investigationId}/stream`, {
    headers,
  });
  if (!res.ok || !res.body) {
    throw new Error(`Failed to open SSE stream (${res.status})`);
  }

  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() || "";

    for (const chunk of chunks) {
      let eventName = "message";
      let dataStr = "";
      for (const line of chunk.split("\n")) {
        if (line.startsWith("event:")) eventName = line.slice(6).trim();
        if (line.startsWith("data:")) dataStr = line.slice(5).trim();
      }
      if (dataStr) {
        onEvent(eventName, JSON.parse(dataStr) as Record<string, unknown>);
      }
    }
  }
}
