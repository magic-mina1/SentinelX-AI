import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { useTheme } from '@/context/ThemeContext';
import LanguageToggle from './LanguageToggle';
import BrandEmblem from './BrandEmblem';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  Bell,
  Search,
  ShieldCheck,
  ShieldAlert,
  Activity,
  PanelLeftOpen,
  Moon,
  Sun,
  CheckCheck,
  AlertTriangle,
  CheckCircle2,
  Info,
  Loader2,
  FileSearch,
  Network,
} from 'lucide-react';
import { api } from '@/services/api';
import type { NotificationItem, SearchResultItem, TelemetryStatus } from '@/types/api';

interface HeaderProps {
  user?: { name?: string; full_name?: string; role?: string; email?: string } | null;
  collapsed?: boolean;
  isMobile?: boolean;
  onMenuClick: () => void;
  onToggleSidebar?: () => void;
  mobileNavOpen?: boolean;
}

const PAGE_TITLES: Record<string, { ar: string; en: string }> = {
  'soc-overview': { ar: 'نظرة عامة على SOC', en: 'SOC Overview' },
  'live-events': { ar: 'الأحداث الحية', en: 'Live Events' },
  'incident-center': { ar: 'مركز الحوادث', en: 'Incident Center' },
  'investigation-room': { ar: 'التحقيق بالذكاء', en: 'AI Investigation' },
  mas: { ar: 'تحليل Anthropic MAS', en: 'Anthropic MAS' },
  'attack-timeline': { ar: 'الخط الزمني للهجوم', en: 'Attack Timeline' },
  'response-center': { ar: 'مركز الاستجابة', en: 'Response Center' },
  'automation-center': { ar: 'مركز الأتمتة', en: 'Automation Center' },
  'agents-infrastructure': { ar: 'الوكلاء والبنية التحتية', en: 'Agents & Infrastructure' },
  reports: { ar: 'التقارير والتحليلات', en: 'Reports & Analytics' },
  notifications: { ar: 'الإشعارات', en: 'Notifications' },
  settings: { ar: 'الإعدادات', en: 'Settings' },
};

/** Human-readable relative time, e.g. "7 days ago" / "منذ 7 أيام". */
function relativeTime(iso: string, lang: string): string {
  const ar = lang !== 'en';
  const diffMinutes = Math.floor((Date.now() - new Date(iso).getTime()) / 60000);
  if (diffMinutes < 1) return ar ? 'الآن' : 'just now';
  if (diffMinutes < 60) {
    return ar
      ? `منذ ${diffMinutes} دقيقة`
      : `${diffMinutes} minute${diffMinutes === 1 ? '' : 's'} ago`;
  }
  const hours = Math.floor(diffMinutes / 60);
  if (hours < 24) {
    return ar ? `منذ ${hours} ساعة` : `${hours} hour${hours === 1 ? '' : 's'} ago`;
  }
  const days = Math.floor(hours / 24);
  if (ar) return days <= 10 ? `منذ ${days} أيام` : `منذ ${days} يوماً`;
  return `${days} day${days === 1 ? '' : 's'} ago`;
}

const SEARCH_GROUPS: Array<{ key: string; ar: string; en: string; types: string[] }> = [
  { key: 'incident', ar: 'الحوادث', en: 'Incidents', types: ['incident'] },
  { key: 'event', ar: 'الأحداث', en: 'Events', types: ['event'] },
  { key: 'investigation', ar: 'التحقيقات', en: 'Investigations', types: ['investigation'] },
  { key: 'technique', ar: 'التقنيات', en: 'Techniques', types: ['technique'] },
  { key: 'report', ar: 'التقارير', en: 'Reports', types: ['report'] },
];

/** Bold the matched part of a search result title/subtitle. */
function renderHighlight(text: string, query: string): React.ReactNode {
  const q = query.trim();
  if (!q) return text;
  const lower = text.toLowerCase();
  const qLower = q.toLowerCase();
  const parts: React.ReactNode[] = [];
  let start = 0;
  let pos = lower.indexOf(qLower);
  let key = 0;
  while (pos !== -1) {
    if (pos > start) parts.push(text.slice(start, pos));
    parts.push(
      <mark key={key++} className="bg-accent/20 text-content rounded px-0.5">
        {text.slice(pos, pos + q.length)}
      </mark>
    );
    start = pos + q.length;
    pos = lower.indexOf(qLower, start);
  }
  if (start < text.length) parts.push(text.slice(start));
  return parts.length ? parts : text;
}

const SEVERITY_STYLE: Record<string, string> = {
  critical: 'bg-danger/10 text-danger',
  high: 'bg-danger/10 text-danger',
  medium: 'bg-accent/10 text-accent',
  low: 'bg-success/10 text-success',
  info: 'bg-info/10 text-info',
  success: 'bg-success/10 text-success',
};

/** Map API search URLs onto the actual frontend routes. */
function resolveSearchUrl(url: string): string {
  const incident = /^\/incidents\?incident=([^&#]+)/.exec(url);
  if (incident) return `/incident-center?incident=${incident[1]}`;
  const event = /^\/events\?event=([^&#]+)/.exec(url);
  if (event) return `/live-events?event=${event[1]}`;
  const investigation = /^\/investigations\/([^/?#]+)/.exec(url);
  if (investigation) return `/investigation-room?investigation=${investigation[1]}`;
  return url;
}

const resultIcon = (type: string) => {
  if (type === 'incident') return ShieldAlert;
  if (type === 'event') return Activity;
  if (type === 'investigation') return FileSearch;
  if (type === 'technique') return Network;
  return Search;
};

export default function Header({
  collapsed = false,
  isMobile = false,
  onMenuClick,
  onToggleSidebar,
  mobileNavOpen = false,
}: HeaderProps) {
  const { lang, locale } = useLanguage();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const L = React.useCallback((ar: string, en: string) => (lang === 'en' ? en : ar), [lang]);
  const section = location.pathname.split('/')[1] || 'soc-overview';
  const titleEntry = PAGE_TITLES[section] ?? PAGE_TITLES['soc-overview'];
  const pageTitle = L(titleEntry.ar, titleEntry.en);

  const [notificationsOpen, setNotificationsOpen] = React.useState(false);
  const [notifications, setNotifications] = React.useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = React.useState(0);
  const [notificationsLoading, setNotificationsLoading] = React.useState(false);
  const [notificationsError, setNotificationsError] = React.useState<string | null>(null);

  const [searchQuery, setSearchQuery] = React.useState('');
  const [searchResults, setSearchResults] = React.useState<SearchResultItem[]>([]);
  const [searchOpen, setSearchOpen] = React.useState(false);
  const [searchLoading, setSearchLoading] = React.useState(false);
  const [searchError, setSearchError] = React.useState<string | null>(null);
  const [activeIndex, setActiveIndex] = React.useState(-1);

  const [telemetry, setTelemetry] = React.useState<TelemetryStatus | null>(null);
  const [telemetryState, setTelemetryState] = React.useState<'loading' | 'ok' | 'error'>('loading');

  const searchBoxRef = React.useRef<HTMLDivElement | null>(null);
  const notificationsRef = React.useRef<HTMLDivElement | null>(null);
  const timerRef = React.useRef<number | undefined>(undefined);

  // Live telemetry from GET /telemetry/status (no hardcoded posture/event rate).
  React.useEffect(() => {
    const controller = new AbortController();
    const load = () => {
      api
        .telemetryStatus(controller.signal)
        .then((res) => {
          if (!controller.signal.aborted) {
            setTelemetry(res);
            setTelemetryState('ok');
          }
        })
        .catch(() => {
          if (!controller.signal.aborted) {
            setTelemetryState((current) => (current === 'ok' ? current : 'error'));
          }
        });
    };
    load();
    const timer = window.setInterval(load, 10000);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, []);

  // Unread notification count polled so the numeric badge stays current.
  const refreshUnread = React.useCallback((signal?: AbortSignal) => {
    return api
      .unreadNotificationCount(signal)
      .then((res) => {
        if (!signal?.aborted) setUnreadCount(res.unread_count);
      })
      .catch(() => undefined);
  }, []);

  React.useEffect(() => {
    const controller = new AbortController();
    void refreshUnread(controller.signal);
    const timer = window.setInterval(() => void refreshUnread(controller.signal), 15000);
    return () => {
      controller.abort();
      window.clearInterval(timer);
    };
  }, [refreshUnread]);

  const loadNotifications = React.useCallback(async () => {
    setNotificationsLoading(true);
    setNotificationsError(null);
    try {
      const res = await api.listNotifications('?limit=20');
      setNotifications(res.items);
      setUnreadCount(res.unread_count);
    } catch (err) {
      setNotificationsError(err instanceof Error ? err.message : L('تعذر تحميل الإشعارات', 'Failed to load notifications'));
    } finally {
      setNotificationsLoading(false);
    }
  }, [L]);

  const toggleNotifications = () => {
    const next = !notificationsOpen;
    setNotificationsOpen(next);
    setSearchOpen(false);
    if (next) void loadNotifications();
  };

  const markNotificationRead = async (item: NotificationItem) => {
    if (!item.is_read) {
      try {
        await api.markNotificationRead(item.id, true);
        setNotifications((current) =>
          current.map((n) => (n.id === item.id ? { ...n, is_read: true, read_at: new Date().toISOString() } : n))
        );
        setUnreadCount((count) => Math.max(0, count - 1));
      } catch (err) {
        setNotificationsError(err instanceof Error ? err.message : L('تعذر تحديث الإشعار', 'Failed to update notification'));
        return;
      }
    }
    if (item.link) {
      setNotificationsOpen(false);
      navigate(item.link);
    } else if (item.incident_id) {
      setNotificationsOpen(false);
      navigate(`/incident-center?incident=${item.incident_id}`);
    }
  };

  const markAllRead = async () => {
    try {
      await api.markAllNotificationsRead();
      const now = new Date().toISOString();
      setNotifications((current) => current.map((n) => ({ ...n, is_read: true, read_at: now })));
      setUnreadCount(0);
    } catch (err) {
      setNotificationsError(err instanceof Error ? err.message : L('تعذر تعليم الإشعارات كمقروءة', 'Failed to mark all as read'));
    }
  };

  // Debounced global search (250 ms) with cancellation of stale responses.
  React.useEffect(() => {
    const query = searchQuery.trim();
    if (timerRef.current) window.clearTimeout(timerRef.current);
    if (query.length < 2) {
      setSearchResults([]);
      setSearchError(null);
      setSearchLoading(false);
      setSearchOpen(false);
      setActiveIndex(-1);
      return undefined;
    }
    const controller = new AbortController();
    setSearchOpen(true);
    setSearchLoading(true);
    setSearchError(null);
    timerRef.current = window.setTimeout(() => {
      api
        .search(query, 8, controller.signal)
        .then((res) => {
          if (controller.signal.aborted) return;
          setSearchResults(res.results);
          setActiveIndex(res.results.length > 0 ? 0 : -1);
          setSearchLoading(false);
        })
        .catch((err) => {
          if (controller.signal.aborted) return;
          if (err instanceof DOMException && err.name === 'AbortError') return;
          setSearchResults([]);
          setSearchError(err instanceof Error ? err.message : L('فشل البحث', 'Search failed'));
          setSearchLoading(false);
        });
    }, 250);
    return () => {
      controller.abort();
      if (timerRef.current) window.clearTimeout(timerRef.current);
    };
  }, [searchQuery, L]);

  React.useEffect(() => {
    const onPointerDown = (event: MouseEvent) => {
      const target = event.target as Node;
      if (searchBoxRef.current && !searchBoxRef.current.contains(target)) setSearchOpen(false);
      if (notificationsRef.current && !notificationsRef.current.contains(target)) setNotificationsOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setSearchOpen(false);
        setNotificationsOpen(false);
      }
    };
    document.addEventListener('mousedown', onPointerDown);
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('mousedown', onPointerDown);
      document.removeEventListener('keydown', onKey);
    };
  }, []);

  const openResult = (item: SearchResultItem) => {
    setSearchOpen(false);
    setSearchQuery('');
    setSearchResults([]);
    navigate(resolveSearchUrl(item.url));
  };

  const handleSearchKeyDown = (event: React.KeyboardEvent<HTMLInputElement>) => {
    if (event.key === 'ArrowDown') {
      event.preventDefault();
      if (searchResults.length > 0) {
        setSearchOpen(true);
        setActiveIndex((index) => (index + 1) % searchResults.length);
      }
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      if (searchResults.length > 0) {
        setSearchOpen(true);
        setActiveIndex((index) => (index <= 0 ? searchResults.length - 1 : index - 1));
      }
    } else if (event.key === 'Enter') {
      if (searchOpen && activeIndex >= 0 && searchResults[activeIndex]) {
        event.preventDefault();
        openResult(searchResults[activeIndex]);
      }
    } else if (event.key === 'Escape') {
      setSearchOpen(false);
    }
  };

  const posture = telemetry?.posture ?? null;
  const postureStyle =
    posture === 'critical'
      ? 'text-danger'
      : posture === 'elevated'
        ? 'text-warning'
        : posture === 'secure'
          ? 'text-success'
          : 'text-muted';
  const postureLabel = !telemetry
    ? telemetryState === 'loading'
      ? L('جارٍ التحميل…', 'Loading…')
      : '—'
    : posture === 'critical'
      ? L('تنبيه حرج نشط', 'Critical Alert Active')
      : posture === 'elevated'
        ? L('خطر مرتفع', 'Elevated Risk')
        : L('النظام آمن', 'System Secure');
  const PostureIcon =
    !telemetry && telemetryState === 'loading'
      ? Loader2
      : posture === 'secure'
        ? ShieldCheck
        : posture === 'critical' || posture === 'elevated'
          ? ShieldAlert
          : Info;
  const postureDataValue = telemetry ? posture : telemetryState;

  const eventRateTooltip = !telemetry
    ? telemetryState === 'error'
      ? L('بيانات القياس غير متاحة', 'Telemetry unavailable')
      : L('جارٍ تحميل بيانات القياس', 'Loading telemetry')
    : telemetry.events_per_second > 0
      ? L(
          'عدد الأحداث المستلمة في آخر 60 ثانية، مقسومة على 60.',
          'Count of events received in the last 60 seconds, divided by 60.'
        )
      : telemetry.last_event_at
        ? L(
            `لا توجد أحداث في آخر 60 ثانية.\nآخر حدث: ${new Date(telemetry.last_event_at).toLocaleString(locale)} (${relativeTime(telemetry.last_event_at, lang)}).\nللحصول على EPS مباشر، بث الأحداث من مدير Wazuh.`,
            `No events in the last 60 seconds.\nLast event: ${new Date(telemetry.last_event_at).toLocaleString(locale)} (${relativeTime(telemetry.last_event_at, lang)}).\nTo get live EPS, stream events from a Wazuh manager.`
          )
        : L(
            'لا توجد أحداث في آخر 60 ثانية.\nآخر حدث: —.\nللحصول على EPS مباشر، بث الأحداث من مدير Wazuh.',
            'No events in the last 60 seconds.\nLast event: —.\nTo get live EPS, stream events from a Wazuh manager.'
          );

  return (
    <header className="sticky top-0 z-40 bg-canvas/90 backdrop-blur-md border-b border-line">
      <div className="flex items-center justify-between gap-3 px-4 sm:px-6 py-3.5">
        <div className="flex items-center gap-2 sm:gap-3 min-w-0">
          {(isMobile ? !mobileNavOpen : collapsed) && (
            <button
              type="button"
              data-testid="sidebar-toggle"
              onClick={isMobile ? onMenuClick : onToggleSidebar}
              className="p-2 rounded-lg hover:bg-line transition-colors text-muted hover:text-content shrink-0"
              aria-label={L('فتح الشريط الجانبي', 'Expand sidebar')}
              title={L('فتح الشريط الجانبي', 'Expand sidebar')}
              aria-controls="app-sidebar"
              aria-expanded={false}
            >
              <PanelLeftOpen className="w-5 h-5" />
            </button>
          )}
          <div className="flex items-center gap-2 min-w-0">
            <BrandEmblem className="w-8 h-8 md:hidden shrink-0" />
            <h1
              data-testid="header-page-title"
              className="text-lg sm:text-xl font-bold text-content tracking-tight truncate"
            >
              {pageTitle}
            </h1>
          </div>

          <div className="hidden md:flex items-center gap-3 px-3 py-1.5 bg-surface-alt rounded-xl border border-line ms-1 xl:ms-3">
            <div className="relative" ref={searchBoxRef}>
              <Search
                className="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-dim pointer-events-none"
                aria-hidden="true"
              />
              <input
                type="text"
                data-testid="global-search-input"
                role="combobox"
                aria-label={L('البحث العالمي', 'Global search')}
                aria-expanded={searchOpen}
                aria-controls="global-search-results"
                aria-autocomplete="list"
                aria-activedescendant={
                  searchOpen && activeIndex >= 0 ? `global-search-option-${activeIndex}` : undefined
                }
                value={searchQuery}
                onChange={(event) => setSearchQuery(event.target.value)}
                onFocus={() => {
                  if (searchQuery.trim().length >= 2) setSearchOpen(true);
                }}
                onKeyDown={handleSearchKeyDown}
                placeholder={L('ابحث في الحوادث والأحداث والتقنيات...', 'Search incidents, events, techniques...')}
                className="w-60 lg:w-80 ps-9 pe-3 py-1.5 bg-canvas border border-line rounded-lg text-sm text-content placeholder:text-dim focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent transition-all"
              />
              {searchOpen && (
                <div
                  id="global-search-results"
                  data-testid="global-search-results"
                  role="listbox"
                  aria-label={L('نتائج البحث', 'Search results')}
                  className="absolute start-0 mt-2 w-[26rem] max-w-[85vw] bg-surface border border-line rounded-xl shadow-2xl z-50 overflow-hidden animate-fade-in max-h-[70vh] overflow-y-auto"
                >
                  {searchLoading && (
                    <div className="flex items-center gap-2 px-4 py-3 text-sm text-muted">
                      <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                      {L('جارٍ البحث...', 'Searching...')}
                    </div>
                  )}
                  {!searchLoading && searchError && (
                    <div role="alert" className="px-4 py-3 text-sm text-danger">
                      {searchError}
                    </div>
                  )}
                  {!searchLoading && !searchError && searchResults.length === 0 && (
                    <div data-testid="global-search-empty" className="px-4 py-3 text-sm text-muted">
                      {L(
                        `لا توجد نتائج لـ "${searchQuery.trim()}"`,
                        `No results for "${searchQuery.trim()}"`
                      )}
                    </div>
                  )}
                  {!searchLoading &&
                    !searchError &&
                    SEARCH_GROUPS.map((group) => {
                      const entries = searchResults
                        .map((item, index) => ({ item, index }))
                        .filter(({ item }) => group.types.includes(item.type));
                      if (entries.length === 0) return null;
                      return (
                        <div key={group.key} data-testid={`global-search-group-${group.key}`} className="py-1">
                          <div className="px-4 py-1 text-[10px] font-semibold uppercase tracking-wide text-dim">
                            {L(group.ar, group.en)}
                          </div>
                          {entries.map(({ item, index }) => {
                            const Icon = resultIcon(item.type);
                            const selected = index === activeIndex;
                            return (
                              <button
                                key={`${item.type}-${item.id}`}
                                id={`global-search-option-${index}`}
                                data-testid="global-search-item"
                                data-type={item.type}
                                type="button"
                                role="option"
                                aria-selected={selected}
                                onMouseEnter={() => setActiveIndex(index)}
                                onClick={() => openResult(item)}
                                className={`w-full flex items-start gap-3 px-4 py-2.5 text-start transition-colors ${
                                  selected ? 'bg-accent/10' : 'hover:bg-line/50'
                                }`}
                              >
                                <Icon className="w-4 h-4 text-accent mt-0.5 shrink-0" aria-hidden="true" />
                                <span className="min-w-0 flex-1">
                                  <span className="block text-sm font-medium text-content truncate">
                                    {renderHighlight(item.title, searchQuery)}
                                  </span>
                                  {item.subtitle && (
                                    <span className="block text-xs text-dim truncate">
                                      {renderHighlight(item.subtitle, searchQuery)}
                                    </span>
                                  )}
                                </span>
                                <span className="text-[10px] uppercase tracking-wide text-dim mt-0.5 shrink-0">
                                  {item.type}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      );
                    })}
                </div>
              )}
            </div>

            <div className="hidden 2xl:flex items-center gap-2">
              <div
                data-testid="header-posture"
                data-posture={postureDataValue}
                className="flex items-center gap-2 px-3 py-1.5 bg-surface rounded-lg border border-line"
                title={
                  telemetry
                    ? `${L('آخر تحديث', 'Last update')}: ${new Date(telemetry.last_updated).toLocaleTimeString(locale)} · ${telemetry.open_incidents} ${L('حوادث مفتوحة', 'open incidents')}`
                    : telemetryState === 'error'
                      ? L('بيانات القياس غير متاحة', 'Telemetry unavailable')
                      : L('جارٍ تحميل بيانات القياس', 'Loading telemetry')
                }
              >
                <PostureIcon
                  className={`w-4 h-4 ${postureStyle} ${!telemetry && telemetryState === 'loading' ? 'animate-spin' : ''}`}
                  aria-hidden="true"
                />
                <span className={`text-sm font-medium ${postureStyle}`}>{postureLabel}</span>
              </div>
              <div className="relative group">
                <div
                  data-testid="header-event-rate"
                  tabIndex={0}
                  className="flex items-center gap-2 px-3 py-1.5 bg-surface rounded-lg border border-line focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                >
                  <Activity className="w-4 h-4 text-accent" aria-hidden="true" />
                  <span className="text-sm font-medium text-accent tabular-nums">
                    {telemetry
                      ? `${telemetry.events_per_second.toFixed(1)} ${L('حدث/ثانية', 'events/sec')}`
                      : '—'}
                  </span>
                </div>
                <div
                  data-testid="header-event-rate-tooltip"
                  role="tooltip"
                  className="hidden group-hover:block group-focus-within:block absolute end-0 top-full mt-2 w-72 p-3 rounded-xl bg-surface border border-line shadow-2xl text-xs leading-relaxed text-content z-50 whitespace-pre-line"
                >
                  {eventRateTooltip}
                </div>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2 sm:gap-3">
          <LanguageToggle />
          <button
            type="button"
            onClick={toggleTheme}
            className="p-2 rounded-lg text-muted hover:text-content hover:bg-line transition-colors"
            aria-label={theme === 'dark' ? L('التبديل إلى الوضع الفاتح', 'Switch to light mode') : L('التبديل إلى الوضع الداكن', 'Switch to dark mode')}
            title={theme === 'dark' ? L('الوضع الفاتح', 'Light mode') : L('الوضع الداكن', 'Dark mode')}
            aria-pressed={theme === 'light'}
          >
            {theme === 'dark' ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
          </button>

          <div className="relative" ref={notificationsRef}>
            <button
              type="button"
              data-testid="notification-bell"
              onClick={toggleNotifications}
              className="relative p-2 rounded-lg hover:bg-line transition-colors text-muted hover:text-content"
              aria-label={`${L('الإشعارات', 'Notifications')}${unreadCount > 0 ? ` (${unreadCount})` : ''}`}
              title={L('الإشعارات', 'Notifications')}
              aria-expanded={notificationsOpen}
              aria-controls="notifications-menu"
            >
              <Bell className="w-5 h-5" aria-hidden="true" />
              {unreadCount > 0 && (
                <span
                  data-testid="notification-badge"
                  className="absolute -top-0.5 -end-0.5 min-w-[1.1rem] h-[1.1rem] px-1 rounded-full bg-danger text-white text-[10px] font-bold leading-[1.1rem] text-center"
                  aria-hidden="true"
                >
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </button>
            {notificationsOpen && (
              <div
                id="notifications-menu"
                data-testid="notification-dropdown"
                className="absolute end-0 mt-2 w-80 max-w-[calc(100vw-2rem)] bg-surface border border-line rounded-xl shadow-2xl z-50 animate-fade-in"
              >
                <div className="flex items-center justify-between gap-2 p-3 border-b border-line">
                  <h3 className="text-sm font-bold text-content">{L('الإشعارات', 'Notifications')}</h3>
                  <button
                    type="button"
                    onClick={() => void markAllRead()}
                    disabled={unreadCount === 0}
                    className="inline-flex items-center gap-1.5 text-xs font-medium text-accent hover:text-accent-soft disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    <CheckCheck className="w-3.5 h-3.5" aria-hidden="true" />
                    {L('تعليم الكل كمقروء', 'Mark all read')}
                  </button>
                </div>
                <div className="max-h-72 overflow-y-auto py-1">
                  {notificationsLoading && (
                    <div className="flex items-center gap-2 p-4 text-sm text-muted">
                      <Loader2 className="w-4 h-4 animate-spin" aria-hidden="true" />
                      {L('جارٍ التحميل...', 'Loading...')}
                    </div>
                  )}
                  {!notificationsLoading && notificationsError && (
                    <div role="alert" className="p-4 text-sm text-danger">
                      {notificationsError}
                    </div>
                  )}
                  {!notificationsLoading && !notificationsError && notifications.length === 0 && (
                    <div className="p-4 text-sm text-muted">
                      {L('لا توجد إشعارات بعد', 'No notifications yet')}
                    </div>
                  )}
                  {!notificationsLoading &&
                    !notificationsError &&
                    notifications.map((n) => {
                      const Icon =
                        n.severity === 'critical' || n.severity === 'high'
                          ? AlertTriangle
                          : n.severity === 'success' || n.type === 'report_ready'
                            ? CheckCircle2
                            : Info;
                      const style = SEVERITY_STYLE[n.severity] || SEVERITY_STYLE.info;
                      return (
                        <button
                          key={n.id}
                          type="button"
                          data-testid="notification-item"
                          data-notification-type={n.type}
                          onClick={() => void markNotificationRead(n)}
                          className={`w-full flex items-start gap-3 p-3 text-start rounded-lg transition-colors hover:bg-line/50 ${
                            n.is_read ? 'opacity-70' : 'bg-canvas/40'
                          }`}
                        >
                          <span className={`w-8 h-8 rounded-lg flex items-center justify-center shrink-0 ${style}`}>
                            <Icon className="w-4 h-4" aria-hidden="true" />
                          </span>
                          <span className="flex-1 min-w-0">
                            <span className="flex items-center gap-2">
                              <span className="text-sm font-medium text-content truncate">{n.title}</span>
                              {!n.is_read && (
                                <span className="w-2 h-2 rounded-full bg-danger shrink-0" aria-label={L('غير مقروء', 'Unread')} />
                              )}
                            </span>
                            <span className="block text-xs text-muted line-clamp-2">{n.message}</span>
                            <span className="block text-[10px] text-dim mt-1">
                              {relativeTime(n.created_at, lang)}
                            </span>
                          </span>
                        </button>
                      );
                    })}
                </div>
                <div className="p-2 border-t border-line">
                  <button
                    type="button"
                    onClick={() => {
                      setNotificationsOpen(false);
                      navigate('/notifications');
                    }}
                    className="w-full py-2 text-sm font-medium text-accent hover:text-accent-soft transition-colors"
                  >
                    {L('عرض كل الإشعارات', 'View all notifications')}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </header>
  );
}
