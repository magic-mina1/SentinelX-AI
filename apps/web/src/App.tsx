import { FormEvent, useEffect, useState } from "react";
import { api, getToken, setToken, streamInvestigationEvents } from "./services/api";
import type {
  AutomationRun,
  DashboardSummary,
  Incident,
  IncidentDetail,
  InvestigationDetail,
  SecurityEvent,
  TimelineEntry,
  UserProfile,
} from "./types/api";

type Tab = "overview" | "events" | "incidents" | "room" | "response" | "automation";

export default function App() {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [tab, setTab] = useState<Tab>("overview");
  const [error, setError] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [eventQuery, setEventQuery] = useState("?limit=50");
  const [filterIp, setFilterIp] = useState("");
  const [filterSeverity, setFilterSeverity] = useState("");
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [runs, setRuns] = useState<AutomationRun[]>([]);

  const [selectedIncident, setSelectedIncident] = useState<IncidentDetail | null>(null);
  const [investigation, setInvestigation] = useState<InvestigationDetail | null>(null);
  const [timeline, setTimeline] = useState<TimelineEntry[]>([]);
  const [progress, setProgress] = useState<string | null>(null);
  const [liveAgents, setLiveAgents] = useState<Record<string, string>>({});
  const [running, setRunning] = useState(false);
  const [resolutionNote, setResolutionNote] = useState("");

  useEffect(() => {
    if (getToken()) {
      api
        .me()
        .then(setUser)
        .catch(() => setToken(null));
    }
  }, []);

  useEffect(() => {
    if (!user || tab === "events") return;
    loadTabData(tab);
  }, [user, tab]);

  useEffect(() => {
    if (!user || tab !== "events") return;
    const controller = new AbortController();
    let timer: number | undefined;
    setError(null);

    async function refreshEvents() {
      try {
        const result = await api.listEvents(eventQuery, controller.signal);
        if (!controller.signal.aborted) {
          setEvents(result.items);
          setError(null);
        }
      } catch (err) {
        if (!controller.signal.aborted) {
          setError(err instanceof Error ? err.message : "Failed to load events");
        }
      } finally {
        if (!controller.signal.aborted) {
          timer = window.setTimeout(refreshEvents, 5000);
        }
      }
    }

    void refreshEvents();
    return () => {
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [user, tab, eventQuery]);

  async function loadTabData(currentTab: Tab) {
    setError(null);
    try {
      if (currentTab === "overview") {
        setSummary(await api.dashboardSummary());
      } else if (currentTab === "incidents" || currentTab === "response") {
        const res = await api.listIncidents();
        setIncidents(res.items);
      } else if (currentTab === "automation") {
        const res = await api.listAutomationRuns();
        setRuns(res.items);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load data");
    }
  }

  async function handleCloseIncident(e: FormEvent) {
    e.preventDefault();
    if (!selectedIncident || !resolutionNote.trim()) return;
    setError(null);
    try {
      await api.closeIncident(selectedIncident.id, resolutionNote.trim());
      setResolutionNote("");
      setSelectedIncident(await api.getIncident(selectedIncident.id));
      setTimeline((await api.getTimeline(selectedIncident.id)).items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to close incident");
    }
  }

  async function handleLogin(e: FormEvent) {
    e.preventDefault();
    setError(null);
    try {
      const res = await api.login(email, password);
      setToken(res.access_token);
      setUser(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  async function openInvestigationRoom(incidentId: string) {
    setError(null);
    setProgress(null);
    setLiveAgents({});
    setInvestigation(null);
    try {
      const detail = await api.getIncident(incidentId);
      const [history, latest] = await Promise.all([
        api.getTimeline(incidentId),
        detail.latest_investigation_id ? api.getInvestigation(detail.latest_investigation_id) : null,
      ]);
      setSelectedIncident(detail);
      setInvestigation(latest);
      setTimeline(history.items);
      setTab("room");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to open incident");
    }
  }

  async function runInvestigation(incidentId: string) {
    setError(null);
    setRunning(true);
    setProgress("Queuing investigation…");
    setLiveAgents({});
    try {
      const triggered = await api.triggerInvestigation(incidentId);
      await streamInvestigationEvents(triggered.investigation_id, (evt, data) => {
        if (typeof data.agent_name === "string") {
          const name = data.agent_name;
          const status = { agent_started: "Running", agent_completed: "Completed", agent_failed: "Failed" }[evt];
          if (status) setLiveAgents((agents) => ({ ...agents, [name]: status }));
          return;
        }
        if (evt === "investigation_started") {
          setProgress(data.mode === "langgraph" ? "Running LangGraph investigation" : "Collecting evidence");
        } else if (evt === "investigation_waiting_approval") {
          setProgress("Awaiting analyst approval");
        } else if (evt === "investigation_failed") {
          setProgress("Investigation failed");
        } else if (evt === "investigation_completed") {
          setProgress(data.status === "partial" ? "Needs analyst review" : "Investigation complete");
        } else if (evt === "investigation_status") {
          setProgress(`Investigation status: ${data.status}`);
        }
      });
      setInvestigation(await api.getInvestigation(triggered.investigation_id));
      setSelectedIncident(await api.getIncident(incidentId));
      setTimeline((await api.getTimeline(incidentId)).items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Investigation failed");
      setProgress("Could not load investigation progress");
    } finally {
      setRunning(false);
    }
  }

  async function handleDecision(actionId: string, decision: "approved" | "rejected") {
    if (!selectedIncident || !investigation) return;
    try {
      await api.submitApproval(
        selectedIncident.id,
        actionId,
        decision,
        `Analyst ${decision} via SOC Console`
      );
      setInvestigation(await api.getInvestigation(investigation.id));
      setTimeline((await api.getTimeline(selectedIncident.id)).items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Approval failed");
    }
  }

  if (!user) {
    return (
      <div className="login-box card">
        <h2>SentinelX AI — SOC Login</h2>
        <p className="muted">Sign in with your SOC role credentials.</p>
        {error && <p style={{ color: "#fca5a5" }}>{error}</p>}
        <form onSubmit={handleLogin} style={{ display: "grid", gap: 12, marginTop: 14 }}>
          <input value={email} onChange={(e) => setEmail(e.target.value)} placeholder="Email" />
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Password"
          />
          <button className="btn" type="submit">
            Sign In
          </button>
        </form>
      </div>
    );
  }

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="brand">SentinelX AI</div>
        <nav className="nav-tabs">
          {(["overview", "events", "incidents", "room", "response", "automation"] as Tab[]).map((t) => (
            <button
              key={t}
              className={`nav-btn ${tab === t ? "active" : ""}`}
              onClick={() => setTab(t)}
            >
              {t === "overview" && "SOC Overview"}
              {t === "events" && "Live Events"}
              {t === "incidents" && "Incident Center"}
              {t === "room" && "Investigation Room"}
              {t === "response" && "Response Center"}
              {t === "automation" && "Automation Center"}
            </button>
          ))}
        </nav>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span className="muted">
            {user.full_name} ({user.role})
          </span>
          <button
            className="btn btn-ghost"
            onClick={() => {
              setToken(null);
              setUser(null);
            }}
          >
            Logout
          </button>
        </div>
      </header>

      <main className="container">
        {error && (
          <div className="card" style={{ borderColor: "#ef4444", marginBottom: 16 }}>
            {error}
          </div>
        )}

        {tab === "overview" && summary && (
          <div className="grid-4">
            <div className="card">
              <div className="muted">Open Incidents</div>
              <div className="metric-value">{summary.open_incidents}</div>
            </div>
            <div className="card">
              <div className="muted">Critical Incidents</div>
              <div className="metric-value" style={{ color: "#fca5a5" }}>
                {summary.critical_count}
              </div>
            </div>
            <div className="card">
              <div className="muted">Events (24h)</div>
              <div className="metric-value">{summary.events_24h}</div>
            </div>
            <div className="card">
              <div className="muted">Pending Approvals</div>
              <div className="metric-value" style={{ color: "#fcd34d" }}>
                {summary.pending_approvals}
              </div>
            </div>
          </div>
        )}

        {tab === "events" && (
          <div className="card">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10, marginBottom: 12 }}>
              <h3 style={{ margin: 0 }}>Live Normalized Security Events</h3>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const qs = new URLSearchParams({ limit: "50" });
                  if (filterIp.trim()) qs.set("src_ip", filterIp.trim());
                  if (filterSeverity.trim()) qs.set("severity", filterSeverity.trim());
                  setEventQuery(`?${qs.toString()}`);
                }}
                style={{ display: "flex", gap: 8, flexWrap: "wrap" }}
              >
                <input
                  value={filterIp}
                  onChange={(e) => setFilterIp(e.target.value)}
                  placeholder="Filter Source IP"
                />
                <input
                  type="number"
                  min={0}
                  max={16}
                  value={filterSeverity}
                  onChange={(e) => setFilterSeverity(e.target.value)}
                  placeholder="Min Rule Level (0-16)"
                  style={{ width: 170 }}
                />
                <button className="btn" type="submit">
                  Apply
                </button>
              </form>
            </div>
            <table>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Category</th>
                  <th>Rule</th>
                  <th>Source IP</th>
                  <th>User</th>
                  <th>Agent</th>
                </tr>
              </thead>
              <tbody>
                {events.map((ev) => (
                  <tr key={ev.id}>
                    <td>{new Date(ev.occurred_at).toLocaleString()}</td>
                    <td>{ev.event_category}</td>
                    <td>
                      [{ev.rule_id}] {ev.rule_description}
                    </td>
                    <td>{ev.src_ip || "—"}</td>
                    <td>{ev.username || "—"}</td>
                    <td>{ev.agent_name || ev.agent_id || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "incidents" && (
          <div className="card">
            <h3>Incident Center</h3>
            <table>
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Severity</th>
                  <th>Risk</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {incidents.map((inc) => (
                  <tr key={inc.id}>
                    <td>{inc.title}</td>
                    <td>
                      <span className={`badge sev-${inc.severity}`}>{inc.severity}</span>
                    </td>
                    <td>{inc.risk_score}</td>
                    <td>{inc.status}</td>
                    <td>
                      <button className="btn" onClick={() => openInvestigationRoom(inc.id)}>
                        Open Room
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "room" && (
          <div style={{ display: "grid", gap: 16 }}>
            {!selectedIncident ? (
              <div className="card">Select an incident from Incident Center to investigate.</div>
            ) : (
              <>
                <div className="card" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
                  <div>
                    <h3 style={{ margin: 0 }}>{selectedIncident.title}</h3>
                    <div className="muted">
                      Severity: {selectedIncident.severity.toUpperCase()} · Risk Score:{" "}
                      {selectedIncident.risk_score} · Status: {selectedIncident.status}
                    </div>
                  </div>
                  {user.role !== "viewer" && (
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                      <button
                        className="btn"
                        disabled={running || selectedIncident.status === "closed"}
                        onClick={() => runInvestigation(selectedIncident.id)}
                      >
                        {running ? "Running…" : "Run Investigation"}
                      </button>
                      {selectedIncident.status !== "closed" && (
                        <form onSubmit={handleCloseIncident} style={{ display: "flex", gap: 8 }}>
                          <input
                            value={resolutionNote}
                            onChange={(e) => setResolutionNote(e.target.value)}
                            placeholder="Resolution note to close..."
                          />
                          <button className="btn btn-ghost" type="submit">
                            Close Incident
                          </button>
                        </form>
                      )}
                    </div>
                  )}
                </div>

                {progress && (
                  <div className="card" aria-live="polite">
                    <h4>Investigation Progress</h4>
                    <p>{progress}</p>
                    {Object.entries(liveAgents).length > 0 && (
                      <ul>
                        {Object.entries(liveAgents).map(([agent, status]) => (
                          <li key={agent}>{agent.replaceAll("_", " ")} · {status}</li>
                        ))}
                      </ul>
                    )}
                  </div>
                )}

                <div className="grid-2">
                  <div className="card">
                    {investigation && (
                      <>
                        <h4>Investigation Summary</h4>
                        <p>{investigation.executive_summary || investigation.status}</p>
                        {investigation.limitations.map((limitation) => (
                          <p key={limitation} className="muted">{limitation}</p>
                        ))}
                        <ul>
                          {investigation.agent_runs.map((run) => (
                            <li key={run.id}>
                              {run.agent_name} · {run.status}
                              {run.agent_name === "log_analyst" && run.output_payload?.summary && (
                                <p>{run.output_payload.summary}</p>
                              )}
                              {!!run.input_summary?.soc_references?.length && (
                                <ul aria-label="SOC references">
                                  {run.input_summary.soc_references
                                    .filter((reference) => reference.url.startsWith("https://"))
                                    .map((reference) => (
                                      <li key={reference.id}>
                                        <a href={reference.url} target="_blank" rel="noreferrer">
                                          {reference.title}
                                        </a>
                                      </li>
                                    ))}
                                </ul>
                              )}
                            </li>
                          ))}
                        </ul>
                      </>
                    )}
                    <h4>Evidence ({investigation?.evidence.length ?? 0})</h4>
                    {(investigation?.evidence || []).map((ev) => (
                      <div key={ev.id} style={{ padding: "8px 0", borderBottom: "1px solid var(--border)" }}>
                        <div>{ev.description}</div>
                        <div className="muted">{ev.evidence_type}</div>
                      </div>
                    ))}
                  </div>

                  <div className="card">
                    <h4>MITRE ATT&CK & Response Actions</h4>
                    {(investigation?.attack_techniques || []).map((t) => (
                      <div key={t.id} style={{ marginBottom: 10 }}>
                        <strong>
                          {t.technique_id} — {t.technique_name}
                        </strong>{" "}
                        <span className="muted">({t.tactic})</span>
                      </div>
                    ))}
                    {(investigation?.response_actions || []).map((act) => (
                      <div key={act.id} style={{ padding: "10px 0", borderTop: "1px solid var(--border)" }}>
                        <div>
                          <strong>{act.action_type}</strong> — {act.description}
                        </div>
                        <div className="muted">Status: {act.approval_status}</div>
                        {act.approval_status === "pending" && user.role !== "viewer" && (
                          <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
                            <button
                              className="btn btn-ok"
                              onClick={() => handleDecision(act.id, "approved")}
                            >
                              Approve
                            </button>
                            <button
                              className="btn btn-danger"
                              onClick={() => handleDecision(act.id, "rejected")}
                            >
                              Reject
                            </button>
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="card">
                  <h4>Attack Timeline</h4>
                  {timeline.map((item, idx) => (
                    <div key={idx} style={{ padding: "6px 0", borderBottom: "1px solid var(--border)" }}>
                      <span className="muted">{new Date(item.timestamp).toLocaleString()}</span> ·{" "}
                      <strong>[{item.entry_type}]</strong> {item.title}
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        )}

        {tab === "response" && (
          <div className="card">
            <h3>Response Center — Pending Human Approvals</h3>
            <table>
              <thead>
                <tr>
                  <th>Incident</th>
                  <th>Severity</th>
                  <th>Risk Score</th>
                  <th>Status</th>
                  <th>Review</th>
                </tr>
              </thead>
              <tbody>
                {incidents
                  .filter((inc) => inc.status === "pending_approval")
                  .map((inc) => (
                    <tr key={inc.id}>
                      <td>{inc.title}</td>
                      <td>
                        <span className={`badge sev-${inc.severity}`}>{inc.severity}</span>
                      </td>
                      <td>{inc.risk_score}</td>
                      <td>{inc.status}</td>
                      <td>
                        <button className="btn btn-ok" onClick={() => openInvestigationRoom(inc.id)}>
                          Review &amp; Approve
                        </button>
                      </td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "automation" && (
          <div className="card">
            <h3>n8n Automation Runs</h3>
            <table>
              <thead>
                <tr>
                  <th>Workflow</th>
                  <th>Status</th>
                  <th>Idempotency Key</th>
                  <th>Triggered At</th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id}>
                    <td>{r.workflow_name}</td>
                    <td>{r.status}</td>
                    <td>{r.idempotency_key}</td>
                    <td>{new Date(r.triggered_at).toLocaleString()}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </div>
  );
}
