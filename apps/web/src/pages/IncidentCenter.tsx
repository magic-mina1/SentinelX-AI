import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { ShieldAlert, Search } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { api } from "@/services/api";
import type { Incident, IncidentDetail } from "@/types/api";

const SEVERITY_STYLE: Record<Incident["severity"], string> = {
  critical: "bg-[#F43F5E]/10 text-[#F43F5E]",
  high: "bg-[#F59E0B]/10 text-[#F59E0B]",
  medium: "bg-[#3B82F6]/10 text-[#3B82F6]",
  low: "bg-[#10B981]/10 text-[#10B981]",
};

export default function IncidentCenter() {
  const { t, locale } = useLanguage();
  const navigate = useNavigate();

  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<IncidentDetail | null>(null);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<"all" | Incident["status"]>("all");
  const [starting, setStarting] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const statusLabel: Record<Incident["status"], string> = {
    open: t("مفتوح"),
    investigating: t("تحقيق"),
    pending_approval: t("بانتظار الموافقة"),
    contained: t("تم الاحتواء"),
    closed: t("تم الحل"),
  };

  useEffect(() => {
    let cancelled = false;
    api
      .listIncidents()
      .then((res) => {
        if (cancelled) return;
        setIncidents(res.items);
        setSelectedId((current) => current ?? res.items[0]?.id ?? null);
      })
      .catch(() => {
        if (!cancelled) setLoadError(t("تعذّر تحميل الحوادث"));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
    // Load once on mount; t only changes the error text language.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    setActionError(null);
    api
      .getIncident(selectedId)
      .then((res) => {
        if (!cancelled) setDetail(res);
      })
      .catch(() => {
        if (!cancelled) setDetail(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return incidents.filter(
      (inc) =>
        (statusFilter === "all" || inc.status === statusFilter) &&
        (!q || inc.title.toLowerCase().includes(q) || inc.id.toLowerCase().includes(q))
    );
  }, [incidents, query, statusFilter]);

  const stats = useMemo(() => {
    const active = incidents.filter((i) => i.status !== "closed");
    const closed = incidents.filter((i) => i.status === "closed" && i.closed_at);
    const avgMinutes = closed.length
      ? Math.round(
          closed.reduce(
            (sum, i) => sum + (new Date(i.closed_at as string).getTime() - new Date(i.created_at).getTime()),
            0
          ) /
            closed.length /
            60000
        )
      : null;
    return {
      active: active.length,
      critical: active.filter((i) => i.severity === "critical").length,
      closed: closed.length,
      avgMinutes,
    };
  }, [incidents]);

  const selected = incidents.find((i) => i.id === selectedId) ?? null;
  const formatTime = (iso: string) => new Date(iso).toLocaleString(locale);

  const openInvestigation = async () => {
    if (!selected) return;
    setActionError(null);
    setStarting(true);
    try {
      let investigationId = detail?.latest_investigation_id ?? null;
      if (!investigationId) {
        const started = await api.triggerInvestigation(selected.id);
        investigationId = started.investigation_id;
      }
      navigate(`/investigation-room?incident=${selected.id}&investigation=${investigationId}`);
    } catch (err) {
      setActionError(err instanceof TypeError ? t("تعذّر الاتصال بالخادم") : t("فشل بدء التحقيق"));
    } finally {
      setStarting(false);
    }
  };

  const stat = (label: string, value: string, color: string) => (
    <div className="card p-4 glass rounded-2xl shadow-card">
      <p className="text-xs text-[#64748B] mb-1">{label}</p>
      <p className={`text-2xl font-bold ${color}`}>{value}</p>
    </div>
  );

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">{t("مركز الحوادث")}</h1>
        <p className="text-[#94A3B8] text-sm">{t("إدارة وتتبع الحوادث الأمنية في النظام")}</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {stat(t("الحوادث النشطة"), String(stats.active), "text-[#F43F5E]")}
        {stat(t("الحرجة اليوم"), String(stats.critical), "text-[#FBBF24]")}
        {stat(t("تم حسمها"), String(stats.closed), "text-[#10B981]")}
        {stat(
          t("متوسط زمن الحل"),
          stats.avgMinutes === null ? "-" : `${stats.avgMinutes} ${t("دقيقة")}`,
          "text-[#3B82F6]"
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <div className="card p-4 glass rounded-2xl flex items-center justify-between gap-4">
            <div className="relative flex-1">
              <Search className="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[#64748B]" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t("البحث في الحوادث...")}
                className="w-full ps-10 pe-4 py-2 bg-[#080D18] border border-[#1E2A3E] rounded-xl text-sm text-white focus:outline-none focus:border-[#3B82F6]"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as "all" | Incident["status"])}
              className="px-3 py-2 bg-[#080D18] border border-[#1E2A3E] rounded-xl text-sm text-[#94A3B8]"
            >
              <option value="all">{t("جميع الحالات")}</option>
              {(Object.keys(statusLabel) as Incident["status"][]).map((s) => (
                <option key={s} value={s}>
                  {statusLabel[s]}
                </option>
              ))}
            </select>
          </div>

          <div className="card glass rounded-2xl overflow-hidden shadow-card">
            <div className="overflow-x-auto">
              <table className="w-full text-start border-collapse">
                <thead className="bg-[#0C1423]">
                  <tr className="text-[#64748B] text-xs border-b border-[#1E2A3E]">
                    <th className="p-4 font-semibold text-start">{t("رقم الحادثة")}</th>
                    <th className="p-4 font-semibold text-start">{t("الشدة")}</th>
                    <th className="p-4 font-semibold text-start">{t("العنوان")}</th>
                    <th className="p-4 font-semibold text-start">{t("الحالة")}</th>
                    <th className="p-4 font-semibold text-start">{t("درجة المخاطر")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1E2A3E]/50">
                  {visible.map((inc) => (
                    <tr
                      key={inc.id}
                      onClick={() => setSelectedId(inc.id)}
                      className={`hover:bg-[#1E2A3E]/30 cursor-pointer transition-colors ${
                        selectedId === inc.id ? "bg-[#3B82F6]/10" : ""
                      }`}
                    >
                      <td className="p-4 font-mono text-sm text-white">{inc.id.slice(0, 8)}</td>
                      <td className="p-4">
                        <span className={`px-2 py-0.5 rounded text-xs font-bold ${SEVERITY_STYLE[inc.severity]}`}>
                          {inc.severity}
                        </span>
                      </td>
                      <td className="p-4 text-sm font-medium text-white">{inc.title}</td>
                      <td className="p-4 text-xs font-bold text-[#3B82F6]">{statusLabel[inc.status]}</td>
                      <td className="p-4 text-sm text-[#94A3B8]">{inc.risk_score} / 100</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {loading && <p className="p-6 text-center text-sm text-[#94A3B8]">{t("جارٍ التحميل...")}</p>}
              {loadError && (
                <p role="alert" className="p-6 text-center text-sm text-red-400">
                  {loadError}
                </p>
              )}
              {!loading && !loadError && visible.length === 0 && (
                <p className="p-6 text-center text-sm text-[#94A3B8]">{t("لا توجد حوادث")}</p>
              )}
            </div>
          </div>
        </div>

        <div className="space-y-4">
          <div className="card p-6 glass rounded-2xl shadow-card space-y-4">
            <h3 className="text-lg font-bold text-white border-b border-[#1E2A3E] pb-3">{t("تفاصيل الحادثة")}</h3>
            {selected ? (
              <>
                <div className="flex items-center justify-between">
                  <span className="text-xl font-bold text-white font-mono">{selected.id.slice(0, 8)}</span>
                  <span className={`px-3 py-1 rounded text-xs font-bold ${SEVERITY_STYLE[selected.severity]}`}>
                    {selected.severity}
                  </span>
                </div>
                <p className="text-sm text-[#94A3B8]">{selected.summary ?? selected.title}</p>
                <div className="p-4 bg-[#080D18] rounded-xl border border-[#1E2A3E] flex items-center justify-between">
                  <div>
                    <p className="text-xs text-[#64748B]">{t("درجة المخاطر")}</p>
                    <p className="text-2xl font-bold text-[#F43F5E]">{selected.risk_score} / 100</p>
                  </div>
                  <div>
                    <p className="text-xs text-[#64748B]">{t("الحالة")}</p>
                    <p className="text-sm font-bold text-[#3B82F6]">{statusLabel[selected.status]}</p>
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <p className="text-xs text-[#64748B] mb-1">{t("عدد الأحداث")}</p>
                    <p className="font-mono text-white">{detail ? detail.event_count : "-"}</p>
                  </div>
                  <div>
                    <p className="text-xs text-[#64748B] mb-1">{t("درجة الثقة")}</p>
                    <p className="font-mono text-white">{selected.confidence_score}</p>
                  </div>
                </div>
                <div>
                  <p className="text-xs text-[#64748B] mb-1">{t("آخر نشاط")}</p>
                  <p className="text-sm text-white">{formatTime(selected.last_seen_at)}</p>
                </div>
                {actionError && (
                  <p role="alert" className="text-sm text-red-400">
                    {actionError}
                  </p>
                )}
                <button
                  onClick={openInvestigation}
                  disabled={starting}
                  className="w-full py-3 bg-[#3B82F6] text-white rounded-xl font-medium hover:bg-[#2563EB] transition-colors shadow-glow-blue flex items-center justify-center gap-2 disabled:opacity-60 disabled:cursor-not-allowed"
                >
                  <ShieldAlert className="w-4 h-4" />{" "}
                  {starting ? t("جارٍ بدء التحقيق...") : t("فتح غرفة التحقيق الذكية")}
                </button>
              </>
            ) : (
              <p className="text-sm text-[#94A3B8]">{t("لا توجد حوادث")}</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}