import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, AlertCircle, ShieldAlert, ClipboardCheck } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { api } from "@/services/api";
import type { DashboardSummary, Incident, SecurityEvent } from "@/types/api";
import Gauge from "@/components/charts/Gauge";
import BarTimeline from "@/components/charts/BarTimeline";
import Donut from "@/components/charts/Donut";
import ConfidenceBars from "@/components/charts/ConfidenceBars";
import GlobeBackdrop from "@/components/charts/GlobeBackdrop";

const SEVERITIES: Incident["severity"][] = ["low", "medium", "high", "critical"];
const SEVERITY_TEXT: Record<Incident["severity"], string> = {
  low: "text-[#3B82F6]",
  medium: "text-[#FBBF24]",
  high: "text-[#F59E0B]",
  critical: "text-[#F43F5E]",
};
const SEVERITY_BAR: Record<Incident["severity"], string> = {
  low: "bg-[#3B82F6]",
  medium: "bg-[#FBBF24]",
  high: "bg-[#F59E0B]",
  critical: "bg-[#F43F5E]",
};
const SEVERITY_LABEL: Record<Incident["severity"], string> = {
  low: "منخفض",
  medium: "متوسط",
  high: "عالي",
  critical: "حرج",
};

export default function SOCOverview() {
  const { t, locale } = useLanguage();
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [recent, setRecent] = useState<Incident[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [confidence, setConfidence] = useState<{ label: string; value: number }[] | null>(null);

  const load = () => {
    setError(null);
    Promise.all([api.dashboardSummary(), api.listIncidents()])
      .then(([s, i]) => {
        setSummary(s);
        setRecent(i.items.slice(0, 5));
      })
      .catch(() => setError(t("تعذّر تحميل البيانات")));
  };

  useEffect(() => {
    load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const distribution = summary?.severity_distribution ?? {};
  const total = SEVERITIES.reduce((sum, s) => sum + (distribution[s] ?? 0), 0);

  useEffect(() => {
    const latest = recent.find((i) => i.status !== "pending_approval") ?? recent[0];
    if (!latest) return;
    api
      .getIncident(latest.id)
      .then((d) => (d.latest_investigation_id ? api.getInvestigation(d.latest_investigation_id) : null))
      .then((inv) => {
        if (!inv || inv.attack_techniques.length === 0) return setConfidence(null);
        setConfidence(inv.attack_techniques.map((x) => ({ label: `${x.technique_id} ${x.technique_name}`, value: x.confidence })));
      })
      .catch(() => setConfidence(null));
  }, [recent]);

  useEffect(() => {
    api.listEvents("?limit=50").then((r) => setEvents(r.items)).catch(() => setEvents([]));
  }, []);

  const now = Date.now();
  const hours = Array.from({ length: 24 }, (_, i) => {
    const start = now - (23 - i) * 3600_000;
    const value = events.filter((e) => {
      const ts = new Date(e.occurred_at).getTime();
      return ts >= start && ts < start + 3600_000;
    }).length;
    return { label: new Date(start).getUTCHours().toString().padStart(2, "0") + ":00", value };
  });
  const topRisk = Math.max(0, ...recent.filter((i) => i.status !== "closed").map((i) => i.risk_score));
  const ipCounts = Object.entries(
    events.reduce<Record<string, number>>((acc, e) => {
      if (e.src_ip) acc[e.src_ip] = (acc[e.src_ip] ?? 0) + 1;
      return acc;
    }, {}),
  ).sort((a, b) => b[1] - a[1]).slice(0, 5);

  const kpis = [
    { label: t("إجمالي الأحداث الأمنية"), value: summary?.events_24h, icon: Activity, hint: t("آخر 24 ساعة") },
    { label: t("الحوادث النشطة"), value: summary?.open_incidents, icon: AlertCircle, hint: "" },
    { label: t("تنبيهات حرجة"), value: summary?.critical_count, icon: ShieldAlert, hint: "" },
    { label: t("إجراءات بانتظار الموافقة"), value: summary?.pending_approvals, icon: ClipboardCheck, hint: "" },
  ];

  return (
    <div className="relative overflow-hidden space-y-6 animate-fade-in">
      <GlobeBackdrop />
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{t("نظرة عامة على SOC")}</h1>
          <p className="text-[#94A3B8] text-sm">{t("حالة الأمان الفعلية والمناظر التهديدية في الوقت الحقيقي")}</p>
        </div>
        <button
          onClick={load}
          className="px-4 py-2 bg-[#111C2E] border border-[#1E2A3E] rounded-xl text-[#94A3B8] hover:text-white hover:border-[#3B82F6] transition-colors text-sm"
        >
          {t("تحديث البيانات")}
        </button>
      </div>

      {error && (
        <p role="alert" className="text-sm text-red-400">
          {error}
        </p>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((kpi) => (
          <div key={kpi.label} className="card p-5 glass rounded-2xl shadow-card">
            <div className="w-10 h-10 rounded-xl bg-[#111C2E] border border-[#1E2A3E] flex items-center justify-center text-[#3B82F6] mb-4">
              <kpi.icon className="w-5 h-5" />
            </div>
            <p className="text-[#64748B] text-sm font-medium mb-1">{kpi.label}</p>
            <div className="flex items-baseline gap-2">
              <span className="text-2xl font-bold text-white">{kpi.value ?? "-"}</span>
              {kpi.hint && <span className="text-xs text-[#64748B]">{kpi.hint}</span>}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 card p-6 glass rounded-2xl shadow-card">
          <h3 className="text-lg font-bold text-white mb-1">{t("نشاط التهديدات")}</h3>
          <p className="text-xs text-[#64748B] mb-4">{t("بحسب آخر 50 حدث (UTC)")}</p>
          <BarTimeline data={hours} />
        </div>
        <div className="space-y-6">
          <div className="card p-6 glass rounded-2xl shadow-card">
            <h3 className="text-lg font-bold text-white mb-2">{t("أعلى درجة خطر")}</h3>
            <Gauge value={topRisk} label={t("الحوادث المفتوحة")} />
          </div>
          <div className="card p-6 glass rounded-2xl shadow-card">
            <h3 className="text-lg font-bold text-white mb-3">{t("أكثر عناوين المصدر")}</h3>
            {ipCounts.map(([ip, n]) => (
              <div key={ip} className="flex justify-between text-sm font-mono py-1">
                <span className="text-[#94A3B8]">{ip}</span>
                <span className="text-[#2DD4BF]">{n}</span>
              </div>
            ))}
            {ipCounts.length === 0 && <p className="text-sm text-[#94A3B8]">{t("لا توجد بيانات")}</p>}
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 card p-6 glass rounded-2xl shadow-card">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-bold text-white">{t("الحوادث الأخيرة")}</h3>
            <Link to="/incident-center" className="text-xs text-[#3B82F6] hover:text-[#60A5FA]">
              {t("عرض الكل →")}
            </Link>
          </div>
          <div className="space-y-3">
            {recent.map((inc) => (
              <Link
                key={inc.id}
                to="/incident-center"
                className="flex items-center justify-between gap-3 p-3 rounded-lg bg-[#111C2E]/50 border border-[#1E2A3E]/50 hover:bg-[#111C2E] transition-colors"
              >
                <div className="flex items-center gap-3 min-w-0">
                  <span className={`w-2 h-2 rounded-full shrink-0 ${SEVERITY_BAR[inc.severity]}`} />
                  <p className="text-sm font-medium text-white truncate">{inc.title}</p>
                </div>
                <div className="flex items-center gap-3 shrink-0">
                  <span className={`text-xs font-bold ${SEVERITY_TEXT[inc.severity]}`}>{t(SEVERITY_LABEL[inc.severity])}</span>
                  <span className="text-xs text-[#64748B]">{new Date(inc.last_seen_at).toLocaleString(locale)}</span>
                </div>
              </Link>
            ))}
            {summary && recent.length === 0 && <p className="text-sm text-[#94A3B8]">{t("لا توجد حوادث")}</p>}
          </div>
        </div>

        <div className="space-y-6">
          <div className="card p-6 glass rounded-2xl shadow-card">
            <h3 className="text-lg font-bold text-white mb-4">{t("إحصائيات الشدة")}</h3>
            <div className="flex items-center gap-4">
              <Donut
                slices={SEVERITIES.map((s) => ({
                  label: s,
                  value: distribution[s] ?? 0,
                  color: { low: "#3B82F6", medium: "#FBBF24", high: "#F59E0B", critical: "#F43F5E" }[s],
                }))}
              />
              <div className="space-y-1 text-sm">
                {SEVERITIES.map((s) => (
                  <div key={s} className="flex justify-between gap-6">
                    <span className="text-[#94A3B8]">{t(SEVERITY_LABEL[s])}</span>
                    <span className={`font-bold ${SEVERITY_TEXT[s]}`}>{distribution[s] ?? 0}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="card p-6 glass rounded-2xl shadow-card">
            <h3 className="text-lg font-bold text-white mb-4">{t("أكثر التكتيكات تكراراً")}</h3>
            <div className="space-y-2">
              {summary?.mitre_top_tactics.map((item) => (
                <div key={item.tactic} className="flex justify-between text-sm">
                  <span className="text-[#94A3B8]">{item.tactic}</span>
                  <span className="font-mono text-[#A78BFA]">{item.count}</span>
                </div>
              ))}
              {summary && summary.mitre_top_tactics.length === 0 && (
                <p className="text-sm text-[#94A3B8]">{t("لا توجد بيانات")}</p>
              )}
            </div>
          </div>

          <div className="card p-6 glass rounded-2xl shadow-card">
            <h3 className="text-lg font-bold text-white mb-4">{t("ثقة تحليل الذكاء الاصطناعي")}</h3>
            {confidence ? <ConfidenceBars items={confidence} /> : <p className="text-sm text-[#94A3B8]">{t("غير متاح")}</p>}
          </div>
        </div>
      </div>
    </div>
  );
}