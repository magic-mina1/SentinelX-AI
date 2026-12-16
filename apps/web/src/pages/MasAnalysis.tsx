import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useSearchParams } from "react-router-dom";
import { BrainCircuit, Play, RefreshCw, ShieldAlert, ShieldCheck, Sparkles, AlertCircle, CheckCircle2, History } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { api } from "@/services/api";
import type { MasRun, MasRunSummary, MasStatus } from "@/types/api";

const ROLE_LABEL: Record<string, { ar: string; en: string }> = {
  telemetry_forensics: { ar: "تحليل البيانات والطب الشرعي", en: "Telemetry / Forensics" },
  threat_intel_mitre: { ar: "استخبارات التهديدات وMITRE", en: "Threat Intel / MITRE" },
  offensive_pentest: { ar: "الهجوم والاختبار الأمني", en: "Offensive / Pentest" },
  lead_soc_commander: { ar: "قائد مركز العمليات", en: "Lead SOC Commander" },
};

const VERDICT_STYLE: Record<string, string> = {
  likely_compromise: "bg-danger/10 text-danger border-danger/30",
  suspicious: "bg-warning/10 text-warning border-warning/30",
  benign: "bg-success/10 text-success border-success/30",
  inconclusive: "bg-info/10 text-info border-info/30",
};

const NVIDIA_MODELS = ["moonshotai/kimi-k3.1-pro", "z-ai/glm-5.3-flash"] as const;

export default function MasAnalysis() {
  const { lang, locale } = useLanguage();
  const L = (ar: string, en: string) => (lang === "en" ? en : ar);
  const [searchParams, setSearchParams] = useSearchParams();
  const runParam = searchParams.get("run");

  const [status, setStatus] = useState<MasStatus | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [runs, setRuns] = useState<MasRunSummary[]>([]);
  const [runsLoading, setRunsLoading] = useState(false);
  const [selectedRun, setSelectedRun] = useState<MasRun | null>(null);
  const [runLoading, setRunLoading] = useState(false);

  const [incidentId, setIncidentId] = useState("");
  const [query, setQuery] = useState("");
  const [eventsJson, setEventsJson] = useState("");
  const [language, setLanguage] = useState<"auto" | "en" | "ar">("auto");
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [analyzing, setAnalyzing] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  const loadStatus = useCallback(async (signal?: AbortSignal) => {
    setStatusError(null);
    try {
      const nextStatus = await api.masStatus(signal);
      if (signal?.aborted) return;
      setStatus(nextStatus);
      setSelectedModel((current) => {
        const listedChoices = NVIDIA_MODELS.filter((model) => nextStatus.available_models.includes(model));
        if (NVIDIA_MODELS.includes(current as (typeof NVIDIA_MODELS)[number]) && (!listedChoices.length || listedChoices.includes(current as (typeof NVIDIA_MODELS)[number]))) return current;
        if (NVIDIA_MODELS.includes(nextStatus.model as (typeof NVIDIA_MODELS)[number]) && (!listedChoices.length || listedChoices.includes(nextStatus.model as (typeof NVIDIA_MODELS)[number]))) return nextStatus.model;
        const availableChoice = listedChoices[0];
        return availableChoice || NVIDIA_MODELS[0];
      });
    } catch (err) {
      if (signal?.aborted) return;
      setStatusError(err instanceof Error ? err.message : L("تعذر تحميل حالة MAS", "Failed to load MAS status"));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lang]);

  const loadRuns = useCallback(async (signal?: AbortSignal) => {
    setRunsLoading(true);
    try {
      const res = await api.listMasRuns("?limit=20", signal);
      if (!signal?.aborted) setRuns(res.items);
    } catch {
      // Run history is secondary; status and errors remain visible above.
    } finally {
      if (!signal?.aborted) setRunsLoading(false);
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void loadStatus(controller.signal);
    void loadRuns(controller.signal);
    return () => controller.abort();
  }, [loadStatus, loadRuns]);

  async function openRun(id: string) {
    setRunLoading(true);
    setRunError(null);
    try {
      setSelectedRun(await api.getMasRun(id));
    } catch (err) {
      setRunError(err instanceof Error ? err.message : L("تعذر تحميل نتيجة التشغيل", "Failed to load run"));
    } finally {
      setRunLoading(false);
    }
  }

  // Open the run named in ?run=<id> (notification deep link) when it changes.
  useEffect(() => {
    if (runParam && selectedRun?.id !== runParam) {
      void openRun(runParam);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runParam]);

  async function runAnalysis(e: FormEvent) {
    e.preventDefault();
    setRunError(null);
    setSelectedRun(null);
    let events: Array<Record<string, unknown>> | undefined;
    if (eventsJson.trim()) {
      try {
        const parsed = JSON.parse(eventsJson);
        if (!Array.isArray(parsed)) throw new Error("events must be a JSON array");
        events = parsed;
      } catch (err) {
        setRunError(
          L(
            `صيغة JSON للأحداث غير صحيحة: ${err instanceof Error ? err.message : ""}`,
            `Invalid events JSON: ${err instanceof Error ? err.message : ""}`
          )
        );
        return;
      }
    }
    if (!incidentId.trim() && !query.trim() && !events) {
      setRunError(L("أدخل معرف حادث أو استعلامًا أو أحداث JSON.", "Provide an incident ID, query, or JSON events."));
      return;
    }
    setAnalyzing(true);
    try {
      const run = await api.analyzeMas({
        ...(incidentId.trim() ? { incident_id: incidentId.trim() } : {}),
        ...(query.trim() ? { query: query.trim() } : {}),
        ...(events ? { events: events as never } : {}),
        language,
        ...(status?.provider === "nvidia" ? { model: selectedModel } : {}),
      });
      setSelectedRun(run);
      setSearchParams({ run: run.id }, { replace: true });
      await loadRuns();
    } catch (err) {
      setRunError(err instanceof Error ? err.message : L("فشل تشغيل MAS", "MAS analysis failed"));
      await loadRuns();
    } finally {
      setAnalyzing(false);
    }
  }

  const agents = selectedRun?.result?.agents;
  const listedNvidiaModels = status?.available_models.filter((model) =>
    NVIDIA_MODELS.includes(model as (typeof NVIDIA_MODELS)[number])
  ) || [];
  const availableNvidiaModels = status?.available_models.length ? listedNvidiaModels : NVIDIA_MODELS;

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-content flex items-center gap-2">
            <BrainCircuit className="w-6 h-6 text-accent" aria-hidden="true" />
            {L("تحليل متعدد الوكلاء (4 وكلاء)", "Four-agent AI analysis")}
          </h1>
          <p className="text-muted text-sm">
            {L(
              "سلسلة وكلاء: البيانات/الطب الشرعي ← استخبارات التهديدات/MITRE ← الهجوم/الاختبار ← قائد SOC.",
              "Pipeline: Telemetry/Forensics → Threat Intel/MITRE → Offensive/Pentest → Lead SOC Commander."
            )}
          </p>
        </div>
        <button
          type="button"
          onClick={() => {
            void loadStatus();
            void loadRuns();
          }}
          className="inline-flex items-center gap-2 px-3 py-2 rounded-xl text-sm border border-line text-muted hover:text-content self-start"
        >
          <RefreshCw className="w-4 h-4" aria-hidden="true" />
          {L("تحديث الحالة", "Refresh status")}
        </button>
      </div>

      {statusError && (
        <div role="alert" className="card p-4 border-danger/40 text-danger text-sm">
          {statusError}
        </div>
      )}

      <div className="card p-4 glass rounded-2xl flex flex-wrap items-center gap-3 text-sm">
        {status ? (
          <>
            <span
              className={`inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border ${
                status.configured && (status.live || status.fallback_live)
                  ? "border-success/30 bg-success/10 text-success"
                  : "border-warning/30 bg-warning/10 text-warning"
              }`}
            >
              {status.configured && (status.live || status.fallback_live) ? <CheckCircle2 className="w-4 h-4" aria-hidden="true" /> : <AlertCircle className="w-4 h-4" aria-hidden="true" />}
              {status.configured
                ? status.live
                  ? L("NVIDIA متاح عبر واجهة النماذج", "NVIDIA model catalog is available")
                  : status.fallback_live
                    ? L("النموذج الاحتياطي JarvisAI متاح", "JarvisAI backup model is available")
                    : L("المفاتيح مضبوطة لكن المزودين غير متاحين", "Keys are configured; providers are unavailable")
                : status.provider === "nvidia"
                  ? L("المزود غير مُهيّأ (NVIDIA_API_KEY مفقود)", "Provider not configured (NVIDIA_API_KEY missing)")
                  : L("المزود غير مُهيّأ (ANTHROPIC_API_KEY مفقود)", "Provider not configured (ANTHROPIC_API_KEY missing)")}
            </span>
            <span className="text-muted">
              {L("المزود", "Provider")}: <strong className="text-content">{status.provider}</strong>
            </span>
            <span className="text-muted">
              {L("النموذج", "Model")}: <strong className="text-content">{status.model}</strong>
            </span>
            {status.base_url && (
              <span className="text-muted font-mono text-xs break-all">{status.base_url}</span>
            )}
            {status.fallback_configured && (
              <span className={status.fallback_live ? "text-success" : "text-warning"}>
                JarvisAI backup · {(status.fallback_models.length ? status.fallback_models : [status.fallback_model]).filter(Boolean).join(" → ")} · {status.fallback_live ? L("متاح", "available") : L("غير متاح", "unavailable")}
              </span>
            )}
            {status.error && <span className="text-danger text-xs">{status.error}</span>}
          </>
        ) : (
          <span className="text-muted">{L("جارٍ تحميل حالة المزود...", "Loading provider status...")}</span>
        )}
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
        {(status?.agents || []).map((agent, index) => (
          <div key={agent.role} className="card p-4 rounded-2xl space-y-1.5">
            <div className="flex items-center gap-2">
              <span className="w-6 h-6 rounded-full bg-accent/10 text-accent text-xs font-bold flex items-center justify-center">
                {index + 1}
              </span>
              <h2 className="text-sm font-semibold text-content">
                {L(ROLE_LABEL[agent.role]?.ar || agent.title, ROLE_LABEL[agent.role]?.en || agent.title)}
              </h2>
            </div>
            <p className="text-xs text-dim">{agent.description}</p>
            <p className="text-[10px] text-muted font-mono">{agent.output_schema}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-5 gap-6">
        <form onSubmit={runAnalysis} className="xl:col-span-2 card p-5 glass rounded-2xl shadow-card space-y-4">
          <h2 className="text-lg font-bold text-content">{L("تشغيل تحليل جديد", "Run new analysis")}</h2>
          <div className="space-y-1.5">
            <label htmlFor="mas-incident" className="text-xs font-medium text-muted">
              {L("معرف الحادث (اختياري)", "Incident ID (optional)")}
            </label>
            <input
              id="mas-incident"
              className="w-full py-2 px-3 bg-canvas border border-line rounded-xl text-sm text-content placeholder:text-dim focus:outline-none focus:border-accent"
              value={incidentId}
              onChange={(e) => setIncidentId(e.target.value)}
              placeholder="UUID"
            />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="mas-query" className="text-xs font-medium text-muted">
              {L("استعلام المحلل", "Analyst query")}
            </label>
            <textarea
              id="mas-query"
              rows={3}
              className="w-full py-2 px-3 bg-canvas border border-line rounded-xl text-sm text-content placeholder:text-dim focus:outline-none focus:border-accent"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={L("حلل محاولات الدخول المشبوهة على الخادم...", "Analyze suspicious login attempts on the server...")}
            />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="mas-events" className="text-xs font-medium text-muted">
              {L("أحداث القياس (JSON اختياري)", "Telemetry events (optional JSON array)")}
            </label>
            <textarea
              id="mas-events"
              rows={5}
              className="w-full py-2 px-3 bg-canvas border border-line rounded-xl text-xs font-mono text-content placeholder:text-dim focus:outline-none focus:border-accent"
              value={eventsJson}
              onChange={(e) => setEventsJson(e.target.value)}
              placeholder='[{"id":"evt-1","description":"..."}]'
            />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="mas-language" className="text-xs font-medium text-muted">
              {L("لغة المخرجات", "Output language")}
            </label>
            <select
              id="mas-language"
              className="w-full py-2 px-3 bg-canvas border border-line rounded-xl text-sm text-content focus:outline-none focus:border-accent"
              value={language}
              onChange={(e) => setLanguage(e.target.value as "auto" | "en" | "ar")}
            >
              <option value="auto">{L("تلقائي", "Auto")}</option>
              <option value="ar">العربية</option>
              <option value="en">English</option>
            </select>
          </div>
          {status?.provider === "nvidia" && (
            <div className="space-y-1.5">
              <label htmlFor="mas-model" className="text-xs font-medium text-muted">
                {L("نموذج NVIDIA", "NVIDIA model")}
              </label>
              <select
                id="mas-model"
                data-testid="mas-model-select"
                className="w-full py-2 px-3 bg-canvas border border-line rounded-xl text-sm text-content focus:outline-none focus:border-accent"
                value={selectedModel}
                onChange={(e) => setSelectedModel(e.target.value)}
              >
                {availableNvidiaModels.map((model) => (
                  <option key={model} value={model}>{model}</option>
                ))}
              </select>
              {status.available_models.length > 0 && availableNvidiaModels.length === 0 && (
                <p role="alert" className="text-xs text-warning">
                  {L("لم يُدرج NVIDIA أيّاً من النموذجين المفعّلين لهذا الموقع.", "NVIDIA did not list either model enabled for this site.")}
                </p>
              )}
            </div>
          )}
          {runError && (
            <div role="alert" className="rounded-xl border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
              {runError}
            </div>
          )}
          <button
            type="submit"
            disabled={analyzing || (status?.provider === "nvidia" && status.available_models.length > 0 && availableNvidiaModels.length === 0)}
            className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-sm font-medium bg-accent-strong text-white hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Play className="w-4 h-4" aria-hidden="true" />
            {analyzing ? L("جارٍ تشغيل الوكلاء الأربعة...", "Running the four agents...") : L("تشغيل تحليل MAS", "Run MAS analysis")}
          </button>
          <p className="text-[11px] text-dim">
            {L(
              status?.provider === "nvidia"
                ? "لا يوجد رد احتياطي ثابت: يتطلب التشغيل مفتاح NVIDIA_API_KEY صالحًا، وأي فشل مزود يظهر كخطأ صريح."
                : "لا يوجد رد احتياطي ثابت: يتطلب التشغيل مفتاح ANTHROPIC_API_KEY صالحًا، وأي فشل مزود يظهر كخطأ صريح.",
              status?.provider === "nvidia"
                ? "Uses NVIDIA first and switches to the configured JarvisAI backup when NVIDIA fails."
                : "No canned fallback: a valid ANTHROPIC_API_KEY is required; provider failures surface explicitly."
            )}
          </p>
        </form>

        <div className="xl:col-span-3 space-y-4">
          {runLoading && <div className="card p-6 text-sm text-muted">{L("جارٍ تحميل النتيجة...", "Loading run...")}</div>}

          {selectedRun && selectedRun.result && agents && (
            <div className="card p-5 glass rounded-2xl shadow-card space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-lg font-bold text-content flex items-center gap-2">
                    <Sparkles className="w-5 h-5 text-accent" aria-hidden="true" />
                    {L("نتيجة التحليل", "Analysis result")}
                  </h2>
                  <p className="text-xs text-dim">
                    {selectedRun.model} · {new Date(selectedRun.created_at).toLocaleString(locale)} ·{" "}
                    {selectedRun.result.usage.input_tokens} in / {selectedRun.result.usage.output_tokens} out tokens
                  </p>
                </div>
                <span
                  className={`px-3 py-1 rounded-full border text-xs font-bold ${
                    VERDICT_STYLE[selectedRun.result.verdict] || "bg-info/10 text-info border-info/30"
                  }`}
                >
                  {selectedRun.result.verdict} · {selectedRun.result.severity}
                </span>
              </div>

              {runError && (
                <div role="alert" className="rounded-xl border border-danger/40 bg-danger/10 px-3 py-2 text-xs text-danger">
                  {runError}
                </div>
              )}

              <p className="text-sm text-content leading-relaxed">{selectedRun.result.summary}</p>
              <p className="text-xs text-muted">
                {L("الثقة", "Confidence")}: {Math.round(selectedRun.result.confidence * 100)}% ·{" "}
                {L("الأدلة المستشهد بها", "Cited events")}: {selectedRun.result.cited_event_ids.join(", ") || "—"}
              </p>

              {selectedRun.result.prioritized_actions.length > 0 && (
                <section className="space-y-2">
                  <h3 className="text-sm font-semibold text-content flex items-center gap-2">
                    <ShieldAlert className="w-4 h-4 text-warning" aria-hidden="true" />
                    {L("الإجراءات الموصى بها (تحتاج موافقة بشرية)", "Recommended actions (human approval required)")}
                  </h3>
                  <div className="space-y-2">
                    {selectedRun.result.prioritized_actions.map((action, index) => (
                      <div key={`${action.action_type}-${index}`} className="rounded-xl border border-line bg-canvas/40 p-3">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold text-content">{action.action_type}</span>
                          <span className="px-2 py-0.5 rounded-full bg-warning/10 text-warning text-[10px] font-bold">
                            {action.priority}
                          </span>
                          <span className="px-2 py-0.5 rounded-full bg-accent/10 text-accent text-[10px] font-bold">
                            {action.requires_approval ? L("يتطلب موافقة", "Approval required") : ""}
                          </span>
                        </div>
                        <p className="text-xs text-muted mt-1">{action.description}</p>
                        {action.event_ids.length > 0 && (
                          <p className="text-[10px] font-mono text-dim mt-1">
                            {L("الأحداث", "Events")}: {action.event_ids.join(", ")}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </section>
              )}

              {selectedRun.result.techniques.length > 0 && (
                <section className="space-y-2">
                  <h3 className="text-sm font-semibold text-content">
                    {L("تقنيات MITRE ATT&CK", "MITRE ATT&CK techniques")}
                  </h3>
                  <div className="overflow-x-auto">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="text-dim">
                          <th className="py-1.5 pe-3 text-start">Technique ID</th>
                          <th className="py-1.5 pe-3 text-start">{L("التقنية", "Technique")}</th>
                          <th className="py-1.5 pe-3 text-start">{L("التكتيك", "Tactic")}</th>
                          <th className="py-1.5 text-start">{L("الأدلة", "Evidence")}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {selectedRun.result.techniques.map((tech, index) => (
                          <tr key={`${tech.technique_id}-${index}`} className="border-t border-line">
                            <td className="py-1.5 pe-3 font-mono text-accent">{tech.technique_id}</td>
                            <td className="py-1.5 pe-3 text-content">{tech.technique_name}</td>
                            <td className="py-1.5 pe-3 text-muted">{tech.tactic}</td>
                            <td className="py-1.5 font-mono text-dim">{tech.evidence_event_ids.join(", ")}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              )}

              {/* Four-agent trace */}
              <section className="space-y-3">
                <h3 className="text-sm font-semibold text-content">{L("مسار الوكلاء الأربعة", "Four-agent trace")}</h3>
                {selectedRun.result.agent_order.map((role) => {
                  const label = ROLE_LABEL[role];
                  const item = agents[role as keyof typeof agents];
                  if (!item) return null;
                  const summary = "summary" in item ? item.summary : "";
                  const cited = "cited_event_ids" in item ? item.cited_event_ids : [];
                  return (
                    <details key={role} open className="rounded-xl border border-line bg-canvas/40 p-3">
                      <summary className="cursor-pointer text-sm font-medium text-content">
                        {L(label?.ar || role, label?.en || role)}
                        <span className="text-xs text-dim font-normal ms-2">
                          {L("اقتباسات", "citations")}: {cited.join(", ") || "—"}
                        </span>
                      </summary>
                      <div className="mt-2 space-y-2 text-xs text-muted">
                        <p>{summary}</p>
                        {role === "telemetry_forensics" && "key_findings" in item && (
                          <>
                            <ul className="list-disc ps-5 space-y-1">
                              {item.key_findings.map((finding, index) => (
                                <li key={index}>{finding}</li>
                              ))}
                            </ul>
                            {item.timeline.length > 0 && (
                              <div className="space-y-1">
                                <p className="font-semibold text-content">{L("الخط الزمني", "Timeline")}</p>
                                {item.timeline.map((step, index) => (
                                  <p key={index}>
                                    <span className="font-mono text-dim">{step.time}</span> — {step.description}{" "}
                                    <span className="font-mono text-accent">[{step.event_ids.join(", ")}]</span>
                                  </p>
                                ))}
                              </div>
                            )}
                          </>
                        )}
                        {role === "offensive_pentest" && "attack_paths" in item && (
                          <>
                            <p className="font-semibold text-content">
                              {L("مسارات الهجوم", "Attack paths")} · {L("التقييم", "Risk rating")}: {item.risk_rating}
                            </p>
                            <ul className="list-disc ps-5 space-y-1">
                              {item.attack_paths.map((path, index) => (
                                <li key={index}>{path}</li>
                              ))}
                            </ul>
                            {item.validation_tests.length > 0 && (
                              <div className="space-y-1">
                                <p className="font-semibold text-content">{L("اختبارات التحقق الآمنة", "Safe validation tests")}</p>
                                {item.validation_tests.map((test, index) => (
                                  <p key={index}>
                                    <strong className="text-content">{test.name}:</strong> {test.description}
                                  </p>
                                ))}
                              </div>
                            )}
                          </>
                        )}
                      </div>
                    </details>
                  );
                })}
              </section>
            </div>
          )}

          {!selectedRun && !runLoading && (
            <div className="card p-6 glass rounded-2xl text-sm text-muted">
              {L(
                "شغّل تحليلًا جديدًا أو اختر تشغيلًا سابقًا من القائمة أدناه لعرض مسار الوكلاء والإجراءات.",
                "Run a new analysis or pick a previous run below to inspect the agent trace and actions."
              )}
            </div>
          )}

          <div className="card p-5 glass rounded-2xl space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-semibold text-content flex items-center gap-2">
                <History className="w-4 h-4 text-accent" aria-hidden="true" />
                {L("تشغيلات سابقة", "Previous runs")}
              </h2>
              {runsLoading && <RefreshCw className="w-4 h-4 animate-spin text-dim" aria-hidden="true" />}
            </div>
            {runs.length === 0 ? (
              <p className="text-xs text-muted">{runsLoading ? L("جارٍ التحميل...", "Loading...") : L("لا توجد تشغيلات محفوظة", "No stored runs")}</p>
            ) : (
              <div className="space-y-2">
                {runs.map((run) => (
                  <button
                    key={run.id}
                    type="button"
                    data-testid="mas-run-item"
                    onClick={() => setSearchParams({ run: run.id }, { replace: true })}
                    className={`w-full text-start rounded-xl border p-3 transition-colors ${
                      selectedRun?.id === run.id ? "border-accent/40 bg-accent/10" : "border-line hover:bg-line/40"
                    }`}
                  >
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <span
                        className={`px-2 py-0.5 rounded-full font-bold ${
                          run.status === "completed"
                            ? "bg-success/10 text-success"
                            : run.status === "failed"
                              ? "bg-danger/10 text-danger"
                              : "bg-warning/10 text-warning"
                        }`}
                      >
                        {run.status}
                      </span>
                      {run.verdict && <span className="text-content">{run.verdict}</span>}
                      <span className="text-dim">{new Date(run.created_at).toLocaleString(locale)}</span>
                    </div>
                    <p className="text-xs text-muted truncate mt-1">{run.query || run.id}</p>
                    {run.error_message && <p className="text-[11px] text-danger mt-1 line-clamp-2">{run.error_message}</p>}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
