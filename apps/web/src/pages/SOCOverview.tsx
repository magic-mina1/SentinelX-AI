import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, AlertCircle, ShieldAlert, ClipboardCheck } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { api } from "@/services/api";
import type { DashboardSummary, Incident } from "@/types/api";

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

  const kpis = [
    { label: t("إجمالي الأحداث الأمنية"), value: summary?.events_24h, icon: Activity, hint: t("آخر 24 ساعة") },
    { label: t("الحوادث النشطة"), value: summary?.open_incidents, icon: AlertCircle, hint: "" },
    { label: t("تنبيهات حرجة"), value: summary?.critical_count, icon: ShieldAlert, hint: "" },
    { label: t("إجراءات بانتظار الموافقة"), value: summary?.pending_approvals, icon: ClipboardCheck, hint: "" },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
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
            <div className="space-y-3">
              {SEVERITIES.map((s) => {
                const count = distribution[s] ?? 0;
                const pct = total ? Math.round((count / total) * 100) : 0;
                return (
                  <div key={s}>
                    <div className="flex justify-between text-sm mb-1">
                      <span className="text-[#94A3B8]">{t(SEVERITY_LABEL[s])}</span>
                      <span className={`font-bold ${SEVERITY_TEXT[s]}`}>
                        {count} ({pct}%)
                      </span>
                    </div>
                    <div className="h-2 w-full bg-[#1E2A3E] rounded-full overflow-hidden">
                      <div className={`h-full ${SEVERITY_BAR[s]}`} style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                );
              })}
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
        </div>
      </div>
    </div>
  );
}