import type {
  AssistantResponse,
  AutomationRun,
  DashboardSummary,
  Incident,
  IncidentDetail,
  InvestigationDetail,
  LoginResponse,
  ReportPreview,
  ReportRequest,
  ResponseAction,
  SecurityEvent,
  TimelineEntry,
  UserProfile,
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
  dashboardSummary: (signal?: AbortSignal) =>
    apiFetch<DashboardSummary>("/dashboard/summary", { signal }),
  listEvents: (params = "", signal?: AbortSignal) =>
    apiFetch<{ items: SecurityEvent[]; total: number }>(`/events${params}`, { signal }),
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
  getTimeline: (incidentId: string) =>
    apiFetch<{ incident_id: string; items: TimelineEntry[] }>(
      `/incidents/${incidentId}/timeline`
    ),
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
  listAutomationRuns: () =>
    apiFetch<{ items: AutomationRun[]; total: number }>("/automation/runs?limit=50"),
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
  onEvent: (eventName: string, data: Record<string, unknown>) => void
): Promise<void> {
  const token = getToken();
  const res = await fetch(`${API_BASE}/investigations/${investigationId}/stream`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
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
