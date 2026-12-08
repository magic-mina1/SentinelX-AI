import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Bot, Layers, ShieldAlert, ShieldCheck, Mic, CheckCircle2, XCircle, Sparkles, Activity } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { useAuth } from "@/hooks/useAuth";
import { api, streamInvestigationEvents } from "@/services/api";
import type { IncidentDetail, InvestigationDetail, ResponseAction } from "@/types/api";
import AssistantBar from "@/components/AssistantBar";

// Order and names match AGENT_OUTPUTS in the API (apps/api integrations/investigation_graph.py).
const AGENTS: { key: string; name: string; role: string; icon: typeof Bot }[] = [
  { key: "log_analyst", name: "محلل السجلات", role: "تحليل السجلات الأمنية واستخراج المؤشرات", icon: Bot },
  { key: "correlation_agent", name: "مرابط الأحداث", role: "ربط الأحداث وتحديد الأنماط المشبوهة", icon: Layers },
  { key: "threat_hunter", name: "صياد التهديدات", role: "البحث عن التهديدات المتقدمة والخبيثة", icon: ShieldAlert },
  { key: "incident_analyst", name: "محلل الحوادث", role: "تقييم درجة الخطورة وتصنيف الحادثة", icon: ShieldCheck },
  { key: "response_advisor", name: "مستشار الاستجابة", role: "توصية بالإجراءات والاستجابة الفورية", icon: Mic },
];

const percent = (value: number) => `${Math.round(value <= 1 ? value * 100 : value)}%`;

export default function InvestigationRoom() {
  const { t, locale } = useLanguage();
  const { user } = useAuth();
  const [params] = useSearchParams();
  const incidentId = params.get("incident");
  const investigationParam = params.get("investigation");

  const [incident, setIncident] = useState<IncidentDetail | null>(null);
  const [investigationId, setInvestigationId] = useState<string | null>(investigationParam);
  const [detail, setDetail] = useState<InvestigationDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [streamError, setStreamError] = useState<string | null>(null);
  const [comment, setComment] = useState("");
  const [deciding, setDeciding] = useState<string | null>(null);
  const [decisionError, setDecisionError] = useState<string | null>(null);

  const streamed = useRef<Set<string>>(new Set());
  const latestRequest = useRef(0);

  const canDecide = user?.role === "analyst" || user?.role === "admin";

  const refresh = useCallback(async (id: string) => {
    const request = ++latestRequest.current;
    try {
      const next = await api.getInvestigation(id);
      // Ignore responses that arrive after a newer request was sent.
      if (request === latestRequest.current) {
        setDetail(next);
        setLoadError(null);
      }
      return next;
    } catch {
      if (request === latestRequest.current) setLoadError(t("تعذّر تحميل التحقيق"));
      return null;
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Incident header, and the latest investigation when the link carries only the incident.
  useEffect(() => {
    if (!incidentId) return;
    let cancelled = false;
    api
      .getIncident(incidentId)
      .then((res) => {
        if (cancelled) return;
        setIncident(res);
        if (!investigationParam && res.latest_investigation_id) {
          setInvestigationId(res.latest_investigation_id);
        }
      })
      .catch(() => {
        if (!cancelled) setLoadError(t("تعذّر تحميل التحقيق"));
      });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [incidentId, investigationParam]);

  // Load the investigation and, when it is only queued, run it by opening its event stream.
  useEffect(() => {
    if (!investigationId) return;
    let cancelled = false;
    void (async () => {
      const first = await refresh(investigationId);
      if (cancelled || !first || first.status !== "queued") return;
      if (streamed.current.has(investigationId)) return;
      streamed.current.add(investigationId);
      try {
        await streamInvestigationEvents(investigationId, () => {
          void refresh(investigationId);
        });
      } catch {
        setStreamError(t("انقطع بث التحقيق"));
      } finally {
        void refresh(investigationId);
      }
    })();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [investigationId, refresh]);

  const decide = async (action: ResponseAction, decision: "approved" | "rejected") => {
    setDecisionError(null);
    setDeciding(action.id);
    try {
      await api.submitApproval(
        action.incident_id,
        action.id,
        decision,
        comment.trim() || "Reviewed in the Investigation Room"
      );
      if (investigationId) await refresh(investigationId);
    } catch {
      setDecisionError(t("فشل تسجيل القرار"));
    } finally {
      setDeciding(null);
    }
  };

  if (!investigationId) {
    return (
      <div className="card p-8 glass rounded-2xl shadow-card text-center space-y-2">
        <h1 className="text-2xl font-bold text-white">{t("غرفة التحقيق")}</h1>
        <p className="text-[#94A3B8] text-sm">{t("اختر حادثة من مركز الحوادث لفتح التحقيق")}</p>
      </div>
    );
  }

  const runs = new Map((detail?.agent_runs ?? []).map((run) => [run.agent_name, run]));
  const statusText: Record<string, string> = {
    queued: t("في الانتظار"),
    running: t("جاري التشغيل"),
    partial: t("بانتظار الموافقة"),
    completed: t("مكتمل"),
    failed: t("فشل"),
  };
  const agentStyle: Record<string, string> = {
    completed: "bg-[#10B981]/10 text-[#10B981] border-[#10B981]/20",
    running: "bg-[#2DD4BF]/10 text-[#2DD4BF] border-[#2DD4BF]/20 animate-pulse",
    failed: "bg-[#F43F5E]/10 text-[#F43F5E] border-[#F43F5E]/20",
    pending: "bg-[#64748B]/10 text-[#64748B] border-[#64748B]/20",
  };
  const actionStatusText: Record<ResponseAction["approval_status"], string> = {
    pending: t("بانتظار الموافقة"),
    approved: t("تم الاعتماد"),
    rejected: t("مرفوض"),
    executed: t("تم التنفيذ"),
    failed: t("فشل"),
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="card p-6 glass rounded-3xl shadow-card border border-[#20363D]">
        <div className="flex flex-col lg:flex-row lg:items-start justify-between gap-6">
          <div className="flex-1 space-y-2">
            <div className="flex flex-wrap items-center gap-3">
              {incident && (
                <span className="px-3 py-1 rounded-full bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-[#F43F5E] text-xs font-bold">
                  {incident.severity}
                </span>
              )}
              <span className="px-3 py-1 rounded-full bg-[#2DD4BF]/10 border border-[#2DD4BF]/30 text-[#2DD4BF] text-xs font-bold">
                {detail ? statusText[detail.status] ?? detail.status : "..."}
              </span>
              {detail && !detail.evidence_sufficient && detail.status !== "queued" && (
                <span className="px-3 py-1 rounded-full bg-[#F59E0B]/10 border border-[#F59E0B]/30 text-[#F59E0B] text-xs font-bold">
                  {t("الأدلة غير كافية للحسم")}
                </span>
              )}
            </div>
            <h1 className="text-3xl font-bold text-white">{incident?.title ?? t("غرفة التحقيق")}</h1>
            <p className="text-[#64748B] text-sm font-mono">{investigationId}</p>
            <div className="flex flex-wrap items-center gap-2 mt-2">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium bg-[#2DD4BF]/15 text-[#2DD4BF] border border-[#2DD4BF]/30">
                <Sparkles className="w-3.5 h-3.5" aria-hidden="true" />
                AI Agent Investigation
              </span>
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium bg-[#FBBF24]/15 text-[#FBBF24] border border-[#FBBF24]/30">
                <Activity className="w-3.5 h-3.5" aria-hidden="true" />
                5 agents
              </span>
            </div>
          </div>
          <div className="flex items-end gap-6">
            <div>
              <div className="text-3xl font-bold text-white">{incident ? incident.risk_score : "-"}</div>
              <div className="text-xs text-[#64748B]">{t("درجة المخاطر / 100")}</div>
            </div>
            <div>
              <div className="text-2xl font-bold text-[#2DD4BF]">{detail ? detail.evidence.length : "-"}</div>
              <div className="text-xs text-[#64748B]">{t("قطعة دليل")}</div>
            </div>
          </div>
        </div>
        <div className="mb-5">
          <AssistantBar investigationId={investigationId} />
        </div>
        {loadError && (
          <p role="alert" className="mt-4 text-sm text-red-400">
            {loadError}
          </p>
        )}
        {streamError && (
          <p role="alert" className="mt-4 text-sm text-red-400">
            {streamError}
          </p>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <div className="lg:col-span-1">
          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center gap-3 mb-5">
              <Bot className="w-5 h-5 text-[#2DD4BF]" />
              <h3 className="text-lg font-bold text-white">{t("التنسيق الذكي للوكلاء")}</h3>
            </div>
            <div className="space-y-3">
              {AGENTS.map((agent) => {
                const run = runs.get(agent.key);
                const state = run ? (run.status in agentStyle ? run.status : "running") : "pending";
                const label =
                  state === "completed" ? t("مكتمل") : state === "running" ? t("جاري التشغيل") : state === "failed" ? t("فشل") : t("في الانتظار");
                return (
                  <div key={agent.key} className="p-3 rounded-xl bg-[#0B171D]/50 border border-[#17292F]/50">
                    <div className="flex items-start gap-3">
                      <div className="w-9 h-9 rounded-lg flex items-center justify-center bg-[#17292F] text-[#2DD4BF]">
                        <agent.icon className="w-5 h-5" />
                      </div>
                      <div className="flex-1">
                        <div className="flex items-center justify-between mb-1 gap-2">
                          <p className="text-sm font-medium text-white">{t(agent.name)}</p>
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${agentStyle[state]}`}>{label}</span>
                        </div>
                        <p className="text-xs text-[#64748B]">{t(agent.role)}</p>
                      </div>
                    </div>
                    {run && (
                      <div className="flex items-start justify-between gap-2 mt-2">
                        <p className="text-xs text-[#94A3B8]">{run.output_payload?.summary ?? ""}</p>
                        {run.duration_ms !== null && (
                          <span className="text-xs font-mono text-[#2DD4BF] shrink-0">
                            {(run.duration_ms / 1000).toFixed(1)}s
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        <div className="lg:col-span-3 space-y-6">
          {detail?.executive_summary && (
            <div className="card p-5 glass rounded-2xl shadow-card space-y-3">
              <h3 className="text-lg font-bold text-white">{t("ملخص التحقيق")}</h3>
              <p className="text-sm text-[#CBD5E1] leading-relaxed">{detail.executive_summary}</p>
              {detail.limitations.length > 0 && (
                <div>
                  <p className="text-xs font-semibold text-[#F59E0B] mb-1">{t("القيود")}</p>
                  <ul className="list-disc ps-5 space-y-1 text-xs text-[#94A3B8]">
                    {detail.limitations.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          )}

          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-white">{t("الأدلة الرقمية")}</h3>
              <span className="text-xs font-bold px-2 py-1 rounded bg-[#10B981]/10 text-[#10B981] border border-[#10B981]/20">
                {detail ? detail.evidence.length : 0} {t("قطعة دليل")}
              </span>
            </div>
            <div className="space-y-3">
              {detail?.evidence.map((ev) => (
                <div key={ev.id} className="p-3 rounded-xl bg-[#0B171D]/50 border border-[#17292F]/50">
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs text-[#64748B]">{ev.evidence_type}</span>
                    <span className="text-[10px] font-mono text-[#2DD4BF]">
                      {new Date(ev.created_at).toLocaleString(locale)}
                    </span>
                  </div>
                  <p className="text-sm text-white leading-relaxed">{ev.description}</p>
                  {ev.event_id && <p className="text-[10px] font-mono text-[#64748B] mt-2">event {ev.event_id.slice(0, 8)}</p>}
                </div>
              ))}
              {detail && detail.evidence.length === 0 && (
                <p className="text-sm text-[#94A3B8]">{t("لا توجد أدلة بعد")}</p>
              )}
            </div>
          </div>

          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center gap-3 mb-4">
              <ShieldAlert className="w-5 h-5 text-[#A78BFA]" />
              <h3 className="text-lg font-bold text-white">{t("تقنيات MITRE ATT&CK")}</h3>
            </div>
            <div className="space-y-3">
              {detail?.attack_techniques.map((tech) => (
                <div key={tech.id} className="p-3 rounded-xl bg-[#0B171D]/50 border border-[#17292F]/50 space-y-2">
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-3">
                      <div className="px-2 h-8 rounded-lg bg-[#A78BFA]/20 flex items-center justify-center text-[#A78BFA] text-xs font-mono">
                        {tech.technique_id}
                      </div>
                      <div>
                        <p className="text-sm font-medium text-white">{tech.technique_name}</p>
                        <p className="text-xs text-[#64748B]">{tech.tactic}</p>
                      </div>
                    </div>
                    <span className="text-xs font-bold text-[#94A3B8]">{percent(tech.confidence)}</span>
                  </div>
                  {tech.rationale && <p className="text-xs text-[#94A3B8] leading-relaxed">{tech.rationale}</p>}
                </div>
              ))}
              {detail && detail.attack_techniques.length === 0 && (
                <p className="text-sm text-[#94A3B8]">{t("لا توجد تقنيات مدعومة بالأدلة")}</p>
              )}
            </div>
          </div>

          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center gap-3 mb-4">
              <ShieldCheck className="w-5 h-5 text-[#10B981]" />
              <h3 className="text-lg font-bold text-white">{t("الإجراءات المقترحة")}</h3>
            </div>
            {canDecide && detail && detail.response_actions.some((a) => a.approval_status === "pending") && (
              <input
                type="text"
                value={comment}
                onChange={(e) => setComment(e.target.value)}
                placeholder={t("تعليق على القرار (اختياري)")}
                className="w-full mb-4 px-4 py-2 bg-[#050B0F] border border-[#17292F] rounded-xl text-sm text-white focus:outline-none focus:border-[#2DD4BF]"
              />
            )}
            <div className="space-y-3">
              {detail?.response_actions.map((action) => (
                <div
                  key={action.id}
                  className="p-4 rounded-xl bg-[#0B171D]/50 border border-[#17292F]/50 flex flex-col md:flex-row md:items-center justify-between gap-4"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span className="font-mono text-[#2DD4BF]">{action.action_type}</span>
                      <span className="text-[#64748B]">{action.priority}</span>
                      <span className="text-[#F59E0B]">{action.operational_risk}</span>
                    </div>
                    <p className="text-sm text-white">{action.description}</p>
                  </div>
                  {action.approval_status === "pending" && canDecide ? (
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        onClick={() => decide(action, "approved")}
                        disabled={deciding !== null}
                        className="flex items-center gap-1 px-4 py-2 bg-[#10B981] text-white rounded-xl text-sm font-medium hover:bg-[#059669] transition-colors disabled:opacity-60"
                      >
                        <CheckCircle2 className="w-4 h-4" /> {t("اعتماد")}
                      </button>
                      <button
                        onClick={() => decide(action, "rejected")}
                        disabled={deciding !== null}
                        className="flex items-center gap-1 px-4 py-2 bg-[#0B171D] border border-[#17292F] text-[#F43F5E] rounded-xl text-sm font-medium hover:bg-[#F43F5E]/10 transition-colors disabled:opacity-60"
                      >
                        <XCircle className="w-4 h-4" /> {t("رفض")}
                      </button>
                    </div>
                  ) : (
                    <span className="px-3 py-1 rounded-xl text-xs font-bold bg-[#2DD4BF]/10 text-[#2DD4BF] shrink-0">
                      {actionStatusText[action.approval_status]}
                    </span>
                  )}
                </div>
              ))}
              {detail && detail.response_actions.length === 0 && (
                <p className="text-sm text-[#94A3B8]">{t("لا توجد إجراءات مقترحة بعد")}</p>
              )}
              {!canDecide && detail && detail.response_actions.length > 0 && (
                <p className="text-xs text-[#64748B]">{t("ليس لديك صلاحية الاعتماد")}</p>
              )}
              {decisionError && (
                <p role="alert" className="text-sm text-red-400">
                  {decisionError}
                </p>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}