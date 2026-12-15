import { useCallback, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { Search, Play, Pause } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { api } from "@/services/api";
import type { SecurityEvent } from "@/types/api";

type Level = "critical" | "high" | "medium" | "low";

// Wazuh rule levels run 0-15.
const levelOf = (ruleLevel: number): Level =>
  ruleLevel >= 12 ? "critical" : ruleLevel >= 10 ? "high" : ruleLevel >= 7 ? "medium" : "low";

const LEVEL_STYLE: Record<Level, string> = {
  critical: "bg-danger/10 text-danger",
  high: "bg-warning/10 text-warning",
  medium: "bg-warning-soft/10 text-warning-soft",
  low: "bg-accent/10 text-accent",
};
const LEVEL_LABEL: Record<Level, string> = { critical: "حرج", high: "عالي", medium: "متوسط", low: "منخفض" };
const REFRESH_MS = 5000;

export default function LiveEvents() {
  const { t, locale } = useLanguage();
  const [searchParams] = useSearchParams();
  const eventParam = searchParams.get("event");
  const [events, setEvents] = useState<SecurityEvent[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(true);
  const [query, setQuery] = useState("");
  const [levelFilter, setLevelFilter] = useState<"all" | Level>("all");
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    (signal?: AbortSignal) =>
      api
        .listEvents("?limit=50", signal)
        .then((res) => {
          setEvents(res.items);
          setError(null);
        })
        .catch((err) => {
          if (!(err instanceof DOMException && err.name === "AbortError")) setError(t("تعذّر تحميل البيانات"));
        }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    []
  );

  // Deep link from global search: select the event even if it is outside the latest 50.
  useEffect(() => {
    if (!eventParam) return undefined;
    setSelectedId(eventParam);
    let cancelled = false;
    api
      .getEvent(eventParam)
      .then((event) => {
        if (cancelled) return;
        setEvents((prev) =>
          prev.some((item) => item.id === event.id)
            ? prev
            : [event as unknown as SecurityEvent, ...prev]
        );
      })
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [eventParam]);

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    if (!isPlaying) return () => controller.abort();
    const timer = setInterval(() => void load(controller.signal), REFRESH_MS);
    return () => {
      clearInterval(timer);
      controller.abort();
    };
  }, [isPlaying, load]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    return events.filter(
      (e) =>
        (levelFilter === "all" || levelOf(e.rule_level) === levelFilter) &&
        (!q ||
          [e.rule_description, e.src_ip, e.agent_name, e.username, e.rule_id]
            .filter(Boolean)
            .some((v) => String(v).toLowerCase().includes(q)))
    );
  }, [events, query, levelFilter]);

  const selected = events.find((e) => e.id === selectedId) ?? visible[0] ?? null;

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-content">{t("الأحداث المباشرة")}</h1>
          <p className="text-muted text-sm">{t("أحداث الأمان في الوقت الفعلي من Wazuh")}</p>
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-dim">{t("تحديث كل 5 ثوانٍ")}</span>
          <button
            onClick={() => setIsPlaying(!isPlaying)}
            className="flex items-center gap-2 px-4 py-2 bg-surface border border-line rounded-xl text-muted hover:text-content transition-colors text-sm"
          >
            {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
            {isPlaying ? t("إيقاف التحديث") : t("تشغيل التحديث")}
          </button>
        </div>
      </div>

      {error && (
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <div className="card p-4 glass rounded-2xl flex items-center justify-between gap-4">
            <div className="relative flex-1">
              <Search className="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-dim" />
              <input
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder={t("البحث في الأحداث...")}
                className="w-full ps-10 pe-4 py-2 bg-canvas border border-line rounded-xl text-sm text-content focus:outline-none focus:border-accent"
              />
            </div>
            <select
              value={levelFilter}
              onChange={(e) => setLevelFilter(e.target.value as "all" | Level)}
              className="px-3 py-2 bg-canvas border border-line rounded-xl text-sm text-muted"
            >
              <option value="all">{t("جميع الشدات")}</option>
              {(Object.keys(LEVEL_LABEL) as Level[]).map((l) => (
                <option key={l} value={l}>
                  {t(LEVEL_LABEL[l])}
                </option>
              ))}
            </select>
          </div>

          <div className="card glass rounded-2xl overflow-hidden shadow-card">
            <div className="overflow-x-auto">
              <table className="w-full border-collapse">
                <thead className="bg-surface-alt">
                  <tr className="text-dim text-xs border-b border-line">
                    <th className="p-4 font-semibold text-start">{t("الوقت")}</th>
                    <th className="p-4 font-semibold text-start">{t("الشدة")}</th>
                    <th className="p-4 font-semibold text-start">{t("نوع الحدث")}</th>
                    <th className="p-4 font-semibold text-start">{t("المصدر IP")}</th>
                    <th className="p-4 font-semibold text-start">{t("الأصل")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/50">
                  {visible.map((evt) => {
                    const level = levelOf(evt.rule_level);
                    return (
                      <tr
                        key={evt.id}
                        onClick={() => setSelectedId(evt.id)}
                        className={`hover:bg-line/30 cursor-pointer transition-colors ${
                          selected?.id === evt.id ? "bg-accent/10" : ""
                        }`}
                      >
                        <td className="p-4 font-mono text-xs text-content whitespace-nowrap">
                          {new Date(evt.occurred_at).toLocaleTimeString(locale)}
                        </td>
                        <td className="p-4">
                          <span className={`px-2 py-0.5 rounded text-xs font-bold ${LEVEL_STYLE[level]}`}>{evt.rule_level}</span>
                        </td>
                        <td className="p-4 text-sm font-medium text-content">{evt.rule_description}</td>
                        <td className="p-4 font-mono text-sm text-accent">{evt.src_ip ?? "-"}</td>
                        <td className="p-4 text-sm text-muted">{evt.agent_name ?? "-"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
              {visible.length === 0 && <p className="p-6 text-center text-sm text-muted">{t("لا توجد أحداث")}</p>}
            </div>
          </div>
        </div>

        <div>
          <div className="card p-6 glass rounded-2xl shadow-card space-y-4">
            <h3 className="text-lg font-bold text-content border-b border-line pb-3">{t("تفاصيل الحدث")}</h3>
            {selected ? (
              <div className="p-3 bg-canvas border border-line rounded-xl text-xs font-mono text-content space-y-1 break-all">
                <p>{t("مستوى:")} <span className="text-accent">{selected.rule_level}</span></p>
                <p>{t("القاعدة:")} <span className="text-success">{selected.rule_id}</span></p>
                <p>{t("المصدر:")} <span className="text-purple">{selected.src_ip ?? "-"}</span></p>
                <p>{t("الهدف:")} <span className="text-danger">{selected.dst_ip ?? selected.agent_name ?? "-"}</span></p>
                <p>{t("المستخدم")}: <span className="text-warning">{selected.username ?? "-"}</span></p>
                <p>{t("الفئة")}: <span className="text-muted">{selected.event_category ?? "-"}</span></p>
                <p className="text-dim">{selected.external_event_id}</p>
              </div>
            ) : (
              <p className="text-sm text-muted">{t("اختر حدثاً لعرض تفاصيله")}</p>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}