import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertCircle,
  BarChart3,
  CheckCircle2,
  ClipboardCheck,
  Pause,
  Play,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  X,
} from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { api } from "@/services/api";
import type {
  DashboardSummary,
  Incident,
  InvestigationDetail,
  SecurityEvent,
} from "@/types/api";
import { buildDemoPayload } from "@/utils/demoData";
import Gauge from "@/components/charts/Gauge";
import BarTimeline, { type TimelineBucket } from "@/components/charts/BarTimeline";
import Donut from "@/components/charts/Donut";
import ConfidenceBars, { type ConfidenceItem } from "@/components/charts/ConfidenceBars";
import GlobeBackdrop from "@/components/charts/GlobeBackdrop";
import AttackVolumeTrend from "@/components/charts/AttackVolumeTrend";
import AssistantBar from "@/components/AssistantBar";
import KpiTile from "@/components/KpiTile";
import { useChartColors } from "@/lib/chartColors";

type TimeRange = "1h" | "6h" | "24h";

const SEVERITIES: Incident["severity"][] = ["low", "medium", "high", "critical"];
const SEVERITY_TEXT: Record<Incident["severity"], string> = {
  low: "text-info-soft",
  medium: "text-warning-soft",
  high: "text-warning",
  critical: "text-danger",
};
const SEVERITY_BAR: Record<Incident["severity"], string> = {
  low: "bg-info",
  medium: "bg-warning-soft",
  high: "bg-warning",
  critical: "bg-danger",
};
const SEVERITY_LABEL: Record<Incident["severity"], string> = {
  low: "منخفض",
  medium: "متوسط",
  high: "عالي",
  critical: "حرج",
};

const EVENTS_MAX_LIMIT = 100; // Matches backend GET /events Query(..., le=100)
const INCIDENTS_MAX_LIMIT = 100; // Matches backend GET /incidents Query(..., le=100)
const POLL_INTERVAL_MS = 10_000;

function formatUtcTimestamp(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(d.getUTCDate()).padStart(2, "0");
  const hh = String(d.getUTCHours()).padStart(2, "0");
  const mi = String(d.getUTCMinutes()).padStart(2, "0");
  const ss = String(d.getUTCSeconds()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd} ${hh}:${mi}:${ss} UTC`;
}

function formatUtcClock(ms: number): string {
  const d = new Date(ms);
  const hh = String(d.getUTCHours()).padStart(2, "0");
  const mi = String(d.getUTCMinutes()).padStart(2, "0");
  const ss = String(d.getUTCSeconds()).padStart(2, "0");
  return `${hh}:${mi}:${ss} UTC`;
}

function bucketEvents(events: SecurityEvent[], range: TimeRange, nowMs: number): TimelineBucket[] {
  const bucketCount = range === "1h" ? 12 : range === "6h" ? 12 : 24;
  const totalWindowMs =
    range === "1h" ? 3600_000 : range === "6h" ? 6 * 3600_000 : 24 * 3600_000;
  const stepMs = totalWindowMs / bucketCount;

  return Array.from({ length: bucketCount }, (_, i) => {
    const start = nowMs - (bucketCount - 1 - i) * stepMs;
    const end = start + stepMs;
    const count = events.filter((e) => {
      const ts = new Date(e.occurred_at).getTime();
      return ts >= start && ts < end;
    }).length;
    const dStart = new Date(start);
    const dEnd = new Date(end);
    const hhmm = (d: Date) =>
      `${String(d.getUTCHours()).padStart(2, "0")}:${String(d.getUTCMinutes()).padStart(2, "0")}`;
    return {
      label: hhmm(dStart),
      rangeLabel: `${hhmm(dStart)}–${hhmm(dEnd)}`,
      value: count,
    };
  });
}

function getRiskBandKey(score: number): Incident["severity"] {
  if (score >= 85) return "critical";
  if (score >= 65) return "high";
  if (score >= 35) return "medium";
  return "low";
}

export default function SOCOverview() {
  const { t, locale } = useLanguage();
  const chartColors = useChartColors();
  const severityColor: Record<Incident["severity"], string> = useMemo(
    () => ({
      low: chartColors.info,
      medium: chartColors.warningSoft,
      high: chartColors.warning,
      critical: chartColors.danger,
    }),
    [chartColors]
  );
  const isDemo =
    typeof window !== "undefined" &&
    new URLSearchParams(window.location.search).get("demo") === "1";

  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incidentsTotal, setIncidentsTotal] = useState<number>(0);
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [eventsTotal, setEventsTotal] = useState<number>(0);
  const [confidenceItems, setConfidenceItems] = useState<ConfidenceItem[] | null>(null);

  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [eventsError, setEventsError] = useState<string | null>(null);
  const [confidenceError, setConfidenceError] = useState<string | null>(null);

  const [timeRange, setTimeRange] = useState<TimeRange>("24h");
  const [selectedSeverity, setSelectedSeverity] = useState<Incident["severity"] | null>(null);
  const [paused, setPaused] = useState<boolean>(false);
  const [lastUpdatedMs, setLastUpdatedMs] = useState<number | null>(null);
  const [pulseNew, setPulseNew] = useState<boolean>(false);

  const abortRef = useRef<AbortController | null>(null);
  const prevEventsTotalRef = useRef<number | null>(null);
  const pulseTimerRef = useRef<number | null>(null);

  const fetchAll = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    if (isDemo) {
      const demo = buildDemoPayload();
      setSummary(demo.summary);
      setIncidents(demo.incidents);
      setIncidentsTotal(demo.incidentsTotal);
      setEvents(demo.events);
      setEventsTotal(demo.eventsTotal);
      setConfidenceItems(
        demo.investigation.attack_techniques.map((x) => ({
          id: x.id,
          label: `${x.technique_id} ${x.technique_name}`,
          value: x.confidence,
        }))
      );
      setError(null);
      setEventsError(null);
      setConfidenceError(null);
      setLoading(false);
      setLastUpdatedMs(Date.now());
      return;
    }

    setError(null);
    setEventsError(null);
    setConfidenceError(null);

    try {
      const [summaryRes, incidentsRes, eventsRes] = await Promise.allSettled([
        api.dashboardSummary(controller.signal),
        api.listIncidents(`?limit=${INCIDENTS_MAX_LIMIT}`, controller.signal),
        api.listEvents(`?limit=${EVENTS_MAX_LIMIT}`, controller.signal),
      ]);

      if (controller.signal.aborted) return;

      if (summaryRes.status === "fulfilled") {
        setSummary(summaryRes.value);
      } else {
        setError(t("تعذّر تحميل البيانات"));
      }

      let fetchedIncidents: Incident[] = [];
      if (incidentsRes.status === "fulfilled") {
        fetchedIncidents = incidentsRes.value.items;
        setIncidents(fetchedIncidents);
        setIncidentsTotal(incidentsRes.value.total);
      } else {
        setError(t("تعذّر تحميل الحوادث"));
      }

      if (eventsRes.status === "fulfilled") {
        const evRes = eventsRes.value;
        setEvents(evRes.items);
        setEventsTotal(evRes.total);
        if (prevEventsTotalRef.current !== null && evRes.total > prevEventsTotalRef.current) {
          setPulseNew(true);
          if (pulseTimerRef.current) window.clearTimeout(pulseTimerRef.current);
          pulseTimerRef.current = window.setTimeout(() => setPulseNew(false), 2000);
        }
        prevEventsTotalRef.current = evRes.total;
      } else {
        setEventsError(t("تعذّر تحميل البيانات"));
      }

      setLastUpdatedMs(Date.now());
      setLoading(false);

      // Find latest completed investigation from fetched incidents
      if (fetchedIncidents.length > 0) {
        const candidates = fetchedIncidents.slice(0, 8);
        let foundInv: InvestigationDetail | null = null;
        for (const inc of candidates) {
          if (controller.signal.aborted) return;
          try {
            const detail = await api.getIncident(inc.id, controller.signal);
            if (!detail.latest_investigation_id) continue;
            const inv = await api.getInvestigation(detail.latest_investigation_id, controller.signal);
            if (inv.status === "completed") {
              foundInv = inv;
              break;
            }
          } catch {
            // Continue scanning next candidate
          }
        }
        if (!controller.signal.aborted) {
          if (foundInv && foundInv.attack_techniques.length > 0) {
            setConfidenceItems(
              foundInv.attack_techniques.map((x) => ({
                id: x.id,
                label: `${x.technique_id} ${x.technique_name}`,
                value: x.confidence,
              }))
            );
          } else {
            setConfidenceItems(null);
          }
        }
      } else {
        setConfidenceItems(null);
      }
    } catch {
      if (!controller.signal.aborted) {
        setError(t("تعذّر تحميل البيانات"));
        setConfidenceError(t("تعذّر تحميل التحقيق"));
        setLoading(false);
      }
    }
  }, [isDemo, t]);

  // Initial load + 10s auto-refresh pausing when tab is hidden or paused
  useEffect(() => {
    void fetchAll();

    const intervalId = window.setInterval(() => {
      if (!paused && !document.hidden) {
        void fetchAll();
      }
    }, POLL_INTERVAL_MS);

    const onVisibility = () => {
      if (!document.hidden && !paused) {
        void fetchAll();
      }
    };
    document.addEventListener("visibilitychange", onVisibility);

    return () => {
      window.clearInterval(intervalId);
      document.removeEventListener("visibilitychange", onVisibility);
      abortRef.current?.abort();
      if (pulseTimerRef.current) window.clearTimeout(pulseTimerRef.current);
    };
  }, [fetchAll, paused]);

  const nowMs = lastUpdatedMs ?? Date.now();

  const timelineBuckets = useMemo(
    () => bucketEvents(events, timeRange, nowMs),
    [events, timeRange, nowMs]
  );

  // Highest risk across ALL fetched open incidents (limit=100), not just top 5
  const openIncidents = useMemo(
    () => incidents.filter((i) => i.status !== "closed"),
    [incidents]
  );
  const topRisk = useMemo(
    () => (openIncidents.length > 0 ? Math.max(...openIncidents.map((i) => i.risk_score)) : 0),
    [openIncidents]
  );
  const topRiskBand = getRiskBandKey(topRisk);

  const ipCounts = useMemo(() => {
    const map: Record<string, number> = {};
    for (const e of events) {
      if (e.src_ip) map[e.src_ip] = (map[e.src_ip] ?? 0) + 1;
    }
    return Object.entries(map)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 5);
  }, [events]);

  const distribution = summary?.severity_distribution ?? {};
  const criticalPlusHigh = useMemo(() => {
    if (!summary) return null;
    return (distribution.critical ?? 0) + (distribution.high ?? 0);
  }, [summary, distribution]);

  const resolvedIncidents = useMemo(
    () => incidents.filter((i) => i.status === "closed").length,
    [incidents]
  );

  const filteredIncidents = useMemo(() => {
    const base = selectedSeverity
      ? incidents.filter((i) => i.severity === selectedSeverity)
      : incidents;
    return base.slice(0, 5);
  }, [incidents, selectedSeverity]);

  const eventsTruncated = eventsTotal > events.length;
  const incidentsTruncated = incidentsTotal > incidents.length;

  return (
    <div className="space-y-5 animate-fade-in">
      {isDemo && (
        <div
          role="status"
          className="px-4 py-2 rounded-xl bg-warning-soft/15 border border-warning-soft/40 text-warning-soft text-xs font-semibold flex items-center justify-between"
        >
          <span>DEMO DATA — {t("بيانات تجريبية للعرض فقط")}</span>
          <span className="font-mono">?demo=1</span>
        </div>
      )}

      {/* Header + Live Controls */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-content">{t("نظرة عامة على SOC")}</h1>
          <p className="text-muted text-sm">
            {t("حالة الأمان الفعلية والمناظر التهديدية في الوقت الحقيقي")}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div
            className="inline-flex items-center gap-2 px-3 py-1.5 rounded-xl bg-surface border border-line text-xs text-secondary"
            title={
              lastUpdatedMs
                ? `${t("التوقيت المحلي")}: ${new Date(lastUpdatedMs).toLocaleString(locale)}`
                : undefined
            }
          >
            <span
              className={`w-2 h-2 rounded-full ${
                paused ? "bg-dim" : "bg-accent motion-safe:animate-pulse"
              }`}
              aria-hidden="true"
            />
            <span className="font-mono">
              {t("آخر تحديث")}: {lastUpdatedMs ? formatUtcClock(lastUpdatedMs) : "—"}
            </span>
          </div>

          <button
            type="button"
            onClick={() => setPaused((p) => !p)}
            aria-pressed={paused}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-raised border border-line text-xs text-secondary hover:text-content hover:border-accent/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent transition-colors"
          >
            {paused ? (
              <>
                <Play className="w-3.5 h-3.5 text-accent" aria-hidden="true" />
                <span>{t("تشغيل التحديث")}</span>
              </>
            ) : (
              <>
                <Pause className="w-3.5 h-3.5 text-muted" aria-hidden="true" />
                <span>{t("إيقاف التحديث")}</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() => void fetchAll()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-raised border border-line text-xs text-secondary hover:text-content hover:border-accent/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-accent transition-colors"
          >
            <RefreshCw className="w-3.5 h-3.5" aria-hidden="true" />
            <span>{t("تحديث البيانات")}</span>
          </button>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="px-4 py-3 rounded-xl bg-danger/10 border border-danger/40 text-sm text-danger-soft"
        >
          {error}
        </div>
      )}

      {/* 3-Zone Main Grid */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-12 gap-5 items-stretch">
        {/* LEFT ZONE: Threat Activity Timeline + Top Source IPs */}
        <div className="lg:col-span-4 flex flex-col gap-5 h-full">
          <section className="card p-5 glass rounded-2xl shadow-card flex flex-col">
            <div className="flex items-start justify-between gap-2 mb-3">
              <div>
                <h2 className="text-base font-bold text-content">{t("نشاط التهديدات")}</h2>
                <p className="text-xs text-muted mt-0.5">
                  {eventsTruncated
                    ? `${events.length} / ${eventsTotal} ${t("أحداث (الحد الأقصى 100)")}, UTC`
                    : `${events.length} ${t("أحداث")}, UTC`}
                </p>
              </div>
              <div
                className="inline-flex rounded-lg bg-canvas border border-line p-0.5"
                role="group"
                aria-label={t("النطاق الزمني")}
              >
                {(["1h", "6h", "24h"] as TimeRange[]).map((r) => (
                  <button
                    key={r}
                    type="button"
                    onClick={() => setTimeRange(r)}
                    aria-pressed={timeRange === r}
                    className={`px-2 py-1 text-[11px] font-mono rounded-md transition-colors focus:outline-none focus-visible:ring-1 focus-visible:ring-accent ${
                      timeRange === r
                        ? "bg-accent/20 text-accent font-semibold"
                        : "text-muted hover:text-content"
                    }`}
                  >
                    {r}
                  </button>
                ))}
              </div>
            </div>

            {loading ? (
              <div className="h-48 skeleton" aria-hidden="true" />
            ) : eventsError ? (
              <p role="alert" className="text-xs text-danger-soft py-6">
                {eventsError}
              </p>
            ) : events.length === 0 ? (
              <p className="text-sm text-muted py-12 text-center">{t("لا توجد أحداث")}</p>
            ) : (
              <BarTimeline
                data={timelineBuckets}
                pulseNew={pulseNew}
                ariaLabel={`${t("نشاط التهديدات")} (${timeRange}, UTC)`}
              />
            )}
          </section>

          <section className="card p-5 glass rounded-2xl shadow-card">
            <h2 className="text-base font-bold text-content mb-3">{t("أكثر عناوين المصدر")}</h2>
            {loading ? (
              <div className="space-y-2">
                <div className="h-5 skeleton" />
                <div className="h-5 skeleton" />
                <div className="h-5 skeleton" />
              </div>
            ) : eventsError ? (
              <p role="alert" className="text-xs text-danger-soft">
                {eventsError}
              </p>
            ) : ipCounts.length === 0 ? (
              <p className="text-sm text-muted">{t("غير متاح")}</p>
            ) : (
              <div className="space-y-1.5">
                {ipCounts.map(([ip, count]) => (
                  <div
                    key={ip}
                    className="flex items-center justify-between text-xs font-mono py-1.5 px-2.5 rounded-lg bg-canvas/70 border border-line/60"
                  >
                    <span className="text-secondary">{ip}</span>
                    <span className="text-accent font-semibold">{count}</span>
                  </div>
                ))}
              </div>
            )}
          </section>
        


          {/* Load Sequence */}
          <section className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-content">{t("تسلسل الحمل")}</h2>
              <BarChart3 className="w-4 h-4 text-accent" aria-hidden="true" />
            </div>
            {loading ? (
              <div className="h-24 skeleton" aria-hidden="true" />
            ) : !summary ? (
              <p className="text-sm text-muted">{t("غير متاح")}</p>
            ) : (
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Activity className="w-4 h-4 text-accent" aria-hidden="true" />
                    <span className="text-xs text-secondary">{t("التنبيهات")}</span>
                  </div>
                  <span className="text-xl font-bold text-content tabular-nums">{summary.events_24h.toLocaleString()}</span>
                </div>
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="w-4 h-4 text-success" aria-hidden="true" />
                    <span className="text-xs text-secondary">{t("تم الحل")}</span>
                  </div>
                  <span className="text-xl font-bold text-success tabular-nums">{resolvedIncidents.toLocaleString()}</span>
                </div>
              </div>
            )}
          </section>




          {/* AI Threat Detection */}
          <section className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-content">{t("كشف التهديدات بالذكاء الاصطناعي")}</h2>
              <Sparkles className="w-4 h-4 text-accent" aria-hidden="true" />
            </div>
            {loading ? (
              <div className="grid grid-cols-2 gap-3">
                <div className="h-16 skeleton" />
                <div className="h-16 skeleton" />
                <div className="h-16 skeleton" />
                <div className="h-16 skeleton" />
              </div>
            ) : !summary ? (
              <p className="text-sm text-muted">{t("غير متاح")}</p>
            ) : (
              <div className="grid grid-cols-2 gap-3">
                <div className="p-3 rounded-xl bg-danger/10 border border-danger/30">
                  <p className="text-[11px] text-danger-soft font-medium">{t("عالي")}</p>
                  <p className="text-xl font-bold text-danger tabular-nums">{distribution.high ?? 0}</p>
                </div>
                <div className="p-3 rounded-xl bg-warning/10 border border-warning/30">
                  <p className="text-[11px] text-warning-soft font-medium">{t("متوسط")}</p>
                  <p className="text-xl font-bold text-warning tabular-nums">{distribution.medium ?? 0}</p>
                </div>
                <div className="p-3 rounded-xl bg-info/10 border border-info/30">
                  <p className="text-[11px] text-info-soft font-medium">{t("منخفض")}</p>
                  <p className="text-xl font-bold text-info tabular-nums">{distribution.low ?? 0}</p>
                </div>
                <div className="p-3 rounded-xl bg-success/10 border border-success/30">
                  <p className="text-[11px] text-success font-medium">{t("Fixed")}</p>
                  <p className="text-xl font-bold text-success tabular-nums">{resolvedIncidents}</p>
                </div>
              </div>
            )}
          </section>
</div>

        {/* CENTER HERO ZONE: Globe + Posture Title + Assistant Bar + Recent Incidents */}
        <div className="lg:col-span-4 flex flex-col gap-5 h-full">
          <section className="relative overflow-hidden card p-5 glass rounded-2xl shadow-card border-accent/25 flex flex-col items-center justify-between text-center min-h-[370px]">
            <div className="relative z-10 w-full flex items-center justify-between text-xs">
              <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-accent/10 text-accent border border-accent/30 font-medium">
                {t("مراقبة الدفاع السيبراني")}
              </span>
              <span className="font-mono text-muted">
                {summary ? `${summary.open_incidents} ${t("الحوادث المفتوحة")}` : t("غير متاح")}
              </span>
            </div>

            <div className="relative my-2 flex items-center justify-center w-full">
              <GlobeBackdrop />
              <div className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none">
                <span className="text-[11px] uppercase tracking-widest text-accent font-semibold">
                  SentinelX AI
                </span>
                <p className="text-3xl font-bold text-content mt-1 tabular-nums">
                  {loading ? "—" : topRisk}
                </p>
                <span className="text-xs text-secondary mt-0.5">{t("أعلى درجة خطر")}</span>
              </div>
            </div>

            <div className="relative z-10 w-full mt-2">
              <AssistantBar />
            </div>
          </section>
          <section className="card p-5 glass rounded-2xl shadow-card flex flex-col h-[340px]">
            <div className="flex items-center justify-between gap-2 mb-3">
              <div className="flex items-center gap-2 min-w-0">
                <h2 className="text-base font-bold text-content truncate">
                  {t("الحوادث الأخيرة")}
                </h2>
                {selectedSeverity && (
                  <button
                    type="button"
                    onClick={() => setSelectedSeverity(null)}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] bg-accent/15 text-accent border border-accent/30 hover:bg-accent/25"
                  >
                    <span>{t(SEVERITY_LABEL[selectedSeverity])}</span>
                    <X className="w-3 h-3" aria-hidden="true" />
                  </button>
                )}
              </div>
              <Link
                to="/incident-center"
                className="text-xs text-accent hover:text-accent-soft shrink-0"
              >
                {t("عرض الكل →")}
              </Link>
            </div>

            {loading ? (
              <div className="space-y-2.5">
                <div className="h-12 skeleton" />
                <div className="h-12 skeleton" />
                <div className="h-12 skeleton" />
              </div>
            ) : filteredIncidents.length === 0 ? (
              <p className="text-sm text-muted py-6 text-center">{t("لا توجد حوادث")}</p>
            ) : (
              <div className="flex-1 overflow-y-auto space-y-2.5 pr-1">
                {filteredIncidents.map((inc) => (
                  <Link
                    key={inc.id}
                    to="/incident-center"
                    className="flex items-center justify-between gap-3 p-3 rounded-xl bg-canvas/70 border border-line hover:border-accent/40 transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span
                        className={`w-2 h-2 rounded-full shrink-0 ${SEVERITY_BAR[inc.severity]}`}
                        aria-hidden="true"
                      />
                      <p className="text-xs font-medium text-content truncate">{inc.title}</p>
                    </div>
                    <div className="flex flex-col items-end shrink-0">
                      <span className={`text-[11px] font-bold ${SEVERITY_TEXT[inc.severity]}`}>
                        {t(SEVERITY_LABEL[inc.severity])}
                      </span>
                      <span
                        className="text-[10px] font-mono text-muted"
                        title={`${t("التوقيت المحلي")}: ${new Date(inc.last_seen_at).toLocaleString(locale)}`}
                      >
                        {formatUtcTimestamp(inc.last_seen_at)}
                      </span>
                    </div>
                  </Link>
                ))}
              </div>
            )}
          </section>
        </div>

        {/* RIGHT RAIL: Global Threat Radar + AI Threat Detection + Load Sequence + Gauge + Donut + ATT&CK + AI Confidence */}
        <div className="md:col-span-2 lg:col-span-4 flex flex-col gap-5">
          {/* Global Threat Radar */}
          <section className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-content">{t("رادار التهديدات العالمي")}</h2>
              <Activity className="w-4 h-4 text-accent" aria-hidden="true" />
            </div>
            {loading ? (
              <div className="h-32 skeleton" aria-hidden="true" />
            ) : !summary ? (
              <p className="text-sm text-muted">{t("غير متاح")}</p>
            ) : (
              <div className="flex flex-col items-center">
                <Gauge
                  value={summary.open_incidents}
                  max={Math.max(10, summary.open_incidents)}
                  label={t("مصادر التهديد النشطة")}
                  bandLabel={summary.critical_count ? `${summary.critical_count} ${t("حرج")}` : undefined}
                />
                <p className="mt-2 text-xs text-muted">
                  {summary.open_incidents} {t("مصادر التهديد النشطة")}
                </p>
              </div>
            )}
          </section>
          <section className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-2">
              <h2 className="text-base font-bold text-content">{t("أعلى درجة خطر")}</h2>
              {incidentsTruncated && (
                <span className="text-[10px] text-muted font-mono">
                  {incidents.length}/{incidentsTotal}
                </span>
              )}
            </div>
            {loading ? (
              <div className="h-32 skeleton" aria-hidden="true" />
            ) : (
              <Gauge
                value={topRisk}
                label={`${t("الحوادث المفتوحة")} (${openIncidents.length})`}
                bandLabel={t(SEVERITY_LABEL[topRiskBand])}
              />
            )}
          </section>

          <section className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-3">
              <h2 className="text-base font-bold text-content">{t("إحصائيات الشدة")}</h2>
              {selectedSeverity && (
                <button
                  type="button"
                  onClick={() => setSelectedSeverity(null)}
                  className="text-[11px] text-accent hover:underline"
                >
                  {t("إلغاء التصفية")}
                </button>
              )}
            </div>
            {loading ? (
              <div className="h-32 skeleton" aria-hidden="true" />
            ) : !summary ? (
              <p className="text-sm text-muted">{t("غير متاح")}</p>
            ) : (
              <div className="flex items-center gap-4">
                <Donut
                  slices={SEVERITIES.map((s) => ({
                    key: s,
                    label: t(SEVERITY_LABEL[s]),
                    value: distribution[s] ?? 0,
                    color: severityColor[s],
                  }))}
                  selectedKey={selectedSeverity}
                  onSelect={(k) => setSelectedSeverity(k as Incident["severity"] | null)}
                  totalLabel={t("الإجمالي")}
                  ariaLabel={t("إحصائيات الشدة")}
                />
                <div className="flex-1 space-y-1.5 text-xs">
                  {SEVERITIES.map((s) => {
                    const isSelected = selectedSeverity === s;
                    return (
                      <button
                        key={s}
                        type="button"
                        onClick={() => setSelectedSeverity(isSelected ? null : s)}
                        aria-pressed={isSelected}
                        className={`w-full flex items-center justify-between px-2 py-1 rounded-lg transition-colors focus:outline-none focus-visible:ring-1 focus-visible:ring-accent ${
                          isSelected
                            ? "bg-accent/15 border border-accent/40"
                            : "hover:bg-canvas/60"
                        }`}
                      >
                        <span className="inline-flex items-center gap-1.5 text-secondary">
                          <span
                            className={`w-2 h-2 rounded-full ${SEVERITY_BAR[s]}`}
                            aria-hidden="true"
                          />
                          {t(SEVERITY_LABEL[s])}
                        </span>
                        <span className={`font-bold tabular-nums ${SEVERITY_TEXT[s]}`}>
                          {distribution[s] ?? 0}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </section>

          <section className="card p-5 glass rounded-2xl shadow-card">
            <h2 className="text-base font-bold text-content mb-3">{t("أكثر التكتيكات تكراراً")}</h2>
            {loading ? (
              <div className="space-y-2">
                <div className="h-5 skeleton" />
                <div className="h-5 skeleton" />
              </div>
            ) : !summary || summary.mitre_top_tactics.length === 0 ? (
              <p className="text-sm text-muted">{t("غير متاح")}</p>
            ) : (
              <div className="space-y-2">
                {summary.mitre_top_tactics.map((item) => (
                  <div key={item.tactic} className="flex justify-between text-xs">
                    <span className="text-secondary">{item.tactic}</span>
                    <span className="font-mono text-accent font-semibold">{item.count}</span>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="card p-5 glass rounded-2xl shadow-card">
            <h2 className="text-base font-bold text-content mb-3">
              {t("ثقة تحليل الذكاء الاصطناعي")}
            </h2>
            {loading ? (
              <div className="space-y-2">
                <div className="h-6 skeleton" />
                <div className="h-6 skeleton" />
              </div>
            ) : confidenceError ? (
              <p role="alert" className="text-xs text-danger-soft">
                {confidenceError}
              </p>
            ) : confidenceItems && confidenceItems.length > 0 ? (
              <ConfidenceBars items={confidenceItems} ariaLabel={t("ثقة تحليل الذكاء الاصطناعي")} />
            ) : (
              <p className="text-sm text-muted">{t("غير متاح")}</p>
            )}
          </section>
        </div>
      </div>

      {/* Bottom KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <KpiTile
          label={t("إجمالي الأحداث الأمنية")}
          value={summary?.events_24h}
          hint={t("آخر 24 ساعة")}
          to="/live-events"
          icon={Activity}
          accentClass="text-accent"
          loading={loading}
          unavailableLabel={t("غير متاح")}
        />
        <KpiTile
          label={t("الحوادث النشطة")}
          value={summary?.open_incidents}
          to="/incident-center"
          icon={AlertCircle}
          accentClass="text-info"
          loading={loading}
          unavailableLabel={t("غير متاح")}
        />
        <KpiTile
          label={t("حوادث حرجة وعالية")}
          value={criticalPlusHigh}
          to="/incident-center"
          icon={ShieldAlert}
          accentClass="text-danger"
          loading={loading}
          unavailableLabel={t("غير متاح")}
        />
        <KpiTile
          label={t("إجراءات بانتظار الموافقة")}
          value={summary?.pending_approvals}
          to="/response-center"
          icon={ClipboardCheck}
          accentClass="text-warning-soft"
          loading={loading}
          unavailableLabel={t("غير متاح")}
        />
      </div>
    </div>
  );
}
