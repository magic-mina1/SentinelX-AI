import { useCallback, useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Bell, CheckCheck, RefreshCw, AlertTriangle, CheckCircle2, Info, ShieldAlert, Zap } from "lucide-react";
import { useLanguage } from "@/i18n/LanguageContext";
import { api } from "@/services/api";
import type { NotificationItem } from "@/types/api";

const SEVERITY_STYLE: Record<string, string> = {
  critical: "bg-danger/10 text-danger border-danger/30",
  high: "bg-warning/10 text-warning border-warning/30",
  medium: "bg-accent/10 text-accent border-accent/30",
  low: "bg-success/10 text-success border-success/30",
  info: "bg-info/10 text-info border-info/30",
};

export default function NotificationsCenter() {
  const { lang, locale } = useLanguage();
  const navigate = useNavigate();
  const L = (ar: string, en: string) => (lang === "en" ? en : ar);

  const [items, setItems] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [filter, setFilter] = useState<"all" | "unread">("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [markingAll, setMarkingAll] = useState(false);
  const [sendingTest, setSendingTest] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      setLoading(true);
      setError(null);
      setNotice(null);
      try {
        const res = await api.listNotifications("?limit=100", signal);
        if (signal?.aborted) return;
        setItems(res.items);
        setUnreadCount(res.unread_count);
      } catch (err) {
        if (signal?.aborted) return;
        setError(err instanceof Error ? err.message : L("تعذر تحميل الإشعارات", "Failed to load notifications"));
      } finally {
        if (!signal?.aborted) setLoading(false);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [lang]
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    const timer = window.setInterval(() => void load(controller.signal), 15000);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [load]);

  const visible = useMemo(
    () => (filter === "unread" ? items.filter((item) => !item.is_read) : items),
    [items, filter]
  );

  async function sendTestAlert() {
    setSendingTest(true);
    setError(null);
    setNotice(null);
    try {
      await api.sendTestAlert({
        severity: "high",
        title: L("تنبيه اختبار", "Test Alert"),
        message: L("هذا تنبيه اختبار من مركز الإشعارات.", "This is a test alert from the Notifications Center."),
      });
      setNotice(L("تم إرسال تنبيه الاختبار.", "Test alert sent."));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : L("تعذر إرسال تنبيه الاختبار", "Failed to send test alert"));
    } finally {
      setSendingTest(false);
    }
  }

  async function markRead(item: NotificationItem, openIncident = false) {
    setBusyId(item.id);
    setError(null);
    try {
      if (!item.is_read) {
        await api.markNotificationRead(item.id, true);
        const now = new Date().toISOString();
        setItems((current) =>
          current.map((n) => (n.id === item.id ? { ...n, is_read: true, read_at: now } : n))
        );
        setUnreadCount((count) => Math.max(0, count - 1));
      }
      if (openIncident && item.incident_id) navigate(`/incident-center?incident=${item.incident_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : L("تعذر تحديث الإشعار", "Failed to update notification"));
    } finally {
      setBusyId(null);
    }
  }

  async function markAllRead() {
    setMarkingAll(true);
    setError(null);
    try {
      await api.markAllNotificationsRead();
      const now = new Date().toISOString();
      setItems((current) => current.map((n) => ({ ...n, is_read: true, read_at: now })));
      setUnreadCount(0);
    } catch (err) {
      setError(err instanceof Error ? err.message : L("تعذر تعليم الإشعارات كمقروءة", "Failed to mark all as read"));
    } finally {
      setMarkingAll(false);
    }
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-content flex items-center gap-2">
            <Bell className="w-6 h-6 text-accent" aria-hidden="true" />
            {L("الإشعارات", "Notifications")}
            {unreadCount > 0 && (
              <span className="px-2 py-0.5 rounded-full bg-danger/10 text-danger text-xs font-bold">
                {unreadCount} {L("غير مقروء", "unread")}
              </span>
            )}
          </h1>
          <p className="text-muted text-sm">
            {L("كل إشعارات الحوادث والموافقات والتقارير داخل التطبيق.", "All in-app incident, approval and report notifications.")}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <div role="group" aria-label={L("تصفية الإشعارات", "Filter notifications")} className="inline-flex rounded-xl border border-line overflow-hidden">
            <button
              type="button"
              onClick={() => setFilter("all")}
              aria-pressed={filter === "all"}
              className={`px-3 py-2 text-sm ${filter === "all" ? "bg-accent/10 text-accent font-semibold" : "text-muted hover:text-content"}`}
            >
              {L("الكل", "All")}
            </button>
            <button
              type="button"
              onClick={() => setFilter("unread")}
              aria-pressed={filter === "unread"}
              className={`px-3 py-2 text-sm border-s border-line ${filter === "unread" ? "bg-accent/10 text-accent font-semibold" : "text-muted hover:text-content"}`}
            >
              {L("غير المقروء", "Unread")}
            </button>
          </div>
          <button
            type="button"
            onClick={() => void load()}
            disabled={loading}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-xl text-sm border border-line text-muted hover:text-content disabled:opacity-50"
          >
            <RefreshCw className={`w-4 h-4 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            {L("تحديث", "Refresh")}
          </button>
          <button
            type="button"
            onClick={() => void markAllRead()}
            disabled={unreadCount === 0 || markingAll}
            className="inline-flex items-center gap-2 px-3 py-2 rounded-xl text-sm bg-accent-strong text-white hover:opacity-90 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <CheckCheck className="w-4 h-4" aria-hidden="true" />
            {L("تعليم الكل كمقروء", "Mark all read")}
          </button>
          <button
            type="button"
            onClick={() => void sendTestAlert()}
            disabled={sendingTest}
            data-testid="send-test-alert"
            className="inline-flex items-center gap-2 px-3 py-2 rounded-xl text-sm border border-line text-accent hover:bg-accent/10 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            <Zap className={`w-4 h-4 ${sendingTest ? "animate-spin" : ""}`} aria-hidden="true" />
            {sendingTest
              ? L("جارٍ الإرسال…", "Sending…")
              : L("إرسال تنبيه اختبار", "Send Test Alert")}
          </button>
        </div>
      </div>

      {notice && (
        <div role="status" className="card p-4 border-success/40 text-success text-sm">
          {notice}
        </div>
      )}

      {error && (
        <div role="alert" className="card p-4 border-danger/40 text-danger text-sm">
          {error}
        </div>
      )}

      <div className="space-y-3">
        {loading && items.length === 0 && (
          <div className="card p-6 text-sm text-muted">{L("جارٍ تحميل الإشعارات...", "Loading notifications...")}</div>
        )}
        {!loading && visible.length === 0 && (
          <div className="card p-8 text-center text-muted">
            <Bell className="w-8 h-8 mx-auto mb-2 text-dim" aria-hidden="true" />
            {filter === "unread"
              ? L("لا توجد إشعارات غير مقروءة", "No unread notifications")
              : L("لا توجد إشعارات بعد", "No notifications yet")}
          </div>
        )}
        {visible.map((item) => {
          const Icon =
            item.severity === "critical" || item.severity === "high"
              ? AlertTriangle
              : item.severity === "low" || item.severity === "success"
                ? CheckCircle2
                : item.severity === "medium"
                  ? ShieldAlert
                  : Info;
          const style = SEVERITY_STYLE[item.severity] || SEVERITY_STYLE.info;
          return (
            <article
              key={item.id}
              className={`card p-4 rounded-2xl flex flex-col sm:flex-row sm:items-start gap-3 ${
                item.is_read ? "opacity-80" : "border-accent/30"
              }`}
            >
              <span className={`w-10 h-10 rounded-xl border flex items-center justify-center shrink-0 ${style}`}>
                <Icon className="w-5 h-5" aria-hidden="true" />
              </span>
              <div className="flex-1 min-w-0 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-sm font-semibold text-content">{item.title}</h2>
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${style}`}>
                    {item.severity}
                  </span>
                  {!item.is_read && (
                    <span className="px-2 py-0.5 rounded-full text-[10px] bg-danger/10 text-danger font-semibold">
                      {L("جديد", "New")}
                    </span>
                  )}
                </div>
                <p className="text-sm text-muted">{item.message}</p>
                <div className="flex flex-wrap items-center gap-3 text-xs text-dim">
                  <span>{new Date(item.created_at).toLocaleString(locale)}</span>
                  {item.channels.length > 0 && (
                    <span>{L("القنوات", "Channels")}: {item.channels.join(" · ")}</span>
                  )}
                </div>
              </div>
              <div className="flex flex-wrap gap-2 sm:flex-col">
                {!item.is_read && (
                  <button
                    type="button"
                    onClick={() => void markRead(item)}
                    disabled={busyId === item.id}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium border border-line text-muted hover:text-content hover:bg-line/50 disabled:opacity-50"
                  >
                    {L("تعليم كمقروء", "Mark read")}
                  </button>
                )}
                {item.incident_id && (
                  <button
                    type="button"
                    onClick={() => void markRead(item, true)}
                    disabled={busyId === item.id}
                    className="px-3 py-1.5 rounded-lg text-xs font-medium bg-accent/10 text-accent border border-accent/30 hover:bg-accent/20 disabled:opacity-50"
                  >
                    {L("فتح الحادث", "Open incident")}
                  </button>
                )}
              </div>
            </article>
          );
        })}
      </div>
    </div>
  );
}
