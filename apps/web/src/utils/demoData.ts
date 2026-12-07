import type {
  DashboardSummary,
  Incident,
  InvestigationDetail,
  SecurityEvent,
} from "@/types/api";

/**
 * Sample data used ONLY when `?demo=1` is explicitly set in the URL.
 * Never imported or returned in normal production execution.
 */
export function buildDemoPayload(): {
  summary: DashboardSummary;
  incidents: Incident[];
  incidentsTotal: number;
  events: SecurityEvent[];
  eventsTotal: number;
  investigation: InvestigationDetail;
} {
  const now = Date.now();
  const iso = (minsAgo: number) => new Date(now - minsAgo * 60_000).toISOString();

  const summary: DashboardSummary = {
    open_incidents: 4,
    critical_count: 1,
    events_24h: 28,
    pending_approvals: 2,
    mitre_top_tactics: [
      { tactic: "Credential Access", count: 4 },
      { tactic: "Privilege Escalation", count: 2 },
      { tactic: "Discovery", count: 1 },
    ],
    severity_distribution: {
      low: 1,
      medium: 2,
      high: 1,
      critical: 1,
    },
  };

  const incidents: Incident[] = [
    {
      id: "demo-inc-1",
      title: "SSH Brute Force Against Bastion Host",
      summary: "Multiple failed SSH logins followed by root probe.",
      status: "pending_approval",
      severity: "critical",
      risk_score: 88,
      confidence_score: 0.91,
      first_seen_at: iso(120),
      last_seen_at: iso(8),
      closed_at: null,
      created_at: iso(120),
      updated_at: iso(8),
    },
    {
      id: "demo-inc-2",
      title: "Sudo Privilege Escalation Attempt",
      summary: "Unexpected sudo execution on db-node-01.",
      status: "investigating",
      severity: "high",
      risk_score: 72,
      confidence_score: 0.84,
      first_seen_at: iso(240),
      last_seen_at: iso(35),
      closed_at: null,
      created_at: iso(240),
      updated_at: iso(35),
    },
    {
      id: "demo-inc-3",
      title: "Port Scan From External Host",
      summary: "Sequential port probes on perimeter.",
      status: "open",
      severity: "medium",
      risk_score: 48,
      confidence_score: 0.76,
      first_seen_at: iso(360),
      last_seen_at: iso(90),
      closed_at: null,
      created_at: iso(360),
      updated_at: iso(90),
    },
    {
      id: "demo-inc-4",
      title: "Anomalous Outbound DNS Query",
      summary: "High-entropy DNS lookup.",
      status: "open",
      severity: "medium",
      risk_score: 41,
      confidence_score: 0.68,
      first_seen_at: iso(500),
      last_seen_at: iso(180),
      closed_at: null,
      created_at: iso(500),
      updated_at: iso(180),
    },
    {
      id: "demo-inc-5",
      title: "Resolved Policy Check",
      summary: "Closed baseline check.",
      status: "closed",
      severity: "low",
      risk_score: 18,
      confidence_score: 0.6,
      first_seen_at: iso(900),
      last_seen_at: iso(600),
      closed_at: iso(580),
      created_at: iso(900),
      updated_at: iso(580),
    },
  ];

  const events: SecurityEvent[] = Array.from({ length: 18 }, (_, i) => ({
    id: `demo-ev-${i + 1}`,
    external_event_id: `wazuh-demo-${i + 1}`,
    source: "wazuh",
    agent_id: "001",
    agent_name: i % 2 === 0 ? "bastion-01" : "db-node-01",
    rule_id: i % 3 === 0 ? "5710" : "5503",
    rule_level: i % 3 === 0 ? 10 : 7,
    rule_description:
      i % 3 === 0 ? "SSH authentication failed" : "PAM user authentication failure",
    src_ip: i % 2 === 0 ? "198.51.100.42" : "203.0.113.19",
    dst_ip: "10.0.1.15",
    username: i % 2 === 0 ? "admin" : "deploy",
    event_category: "authentication_failure",
    occurred_at: iso(i * 22 + 3),
    ingested_at: iso(i * 22 + 2),
  }));

  const investigation: InvestigationDetail = {
    id: "demo-inv-1",
    incident_id: "demo-inc-1",
    status: "completed",
    executive_summary: "Correlated SSH brute-force activity targeting bastion-01.",
    limitations: [],
    evidence_sufficient: true,
    agent_runs: [],
    evidence: [],
    attack_techniques: [
      {
        id: "demo-t1",
        tactic: "Credential Access",
        technique_id: "T1110",
        technique_name: "Brute Force",
        confidence: 0.91,
        evidence_ids: ["demo-ev-1"],
        rationale: "Repeated SSH authentication failures from 198.51.100.42.",
      },
      {
        id: "demo-t2",
        tactic: "Privilege Escalation",
        technique_id: "T1068",
        technique_name: "Exploitation for Privilege Escalation",
        confidence: 0.74,
        evidence_ids: ["demo-ev-2"],
        rationale: "Follow-up sudo attempt observed.",
      },
    ],
    response_actions: [],
  };

  return {
    summary,
    incidents,
    incidentsTotal: incidents.length,
    events,
    eventsTotal: events.length,
    investigation,
  };
}
