import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import {
  AlertCircle,
  BarChart3,
  Calendar,
  Check,
  ChevronDown,
  Download,
  FileText,
  Filter,
  Globe2,
  Layers,
  ListFilter,
  Loader2,
  RefreshCw,
  Search,
  ShieldAlert,
  Sparkles,
} from 'lucide-react';
import { api } from '@/services/api';
import { useChartColors } from '@/lib/chartColors';

const SEVERITY_ORDER = ['critical', 'high', 'medium', 'low'];
const SEVERITY_LABEL = {
  critical: 'حرج',
  high: 'عالي',
  medium: 'متوسط',
  low: 'منخفض',
};
const SEVERITY_BADGE = {
  critical: 'bg-danger/10 text-danger border-danger/30',
  high: 'bg-warning/10 text-warning border-warning/30',
  medium: 'bg-warning-soft/10 text-warning-soft border-warning-soft/30',
  low: 'bg-info/10 text-info border-info/30',
};
const STATUS_LABEL = {
  open: 'مفتوح',
  investigating: 'قيد التحقيق',
  pending_approval: 'بانتظار الموافقة',
  contained: 'تم الاحتواء',
  closed: 'مغلق',
};

const pad = (value) => String(value).padStart(2, '0');

function toLocalInput(date) {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function daysAgo(days) {
  const date = new Date();
  date.setDate(date.getDate() - days);
  return date;
}

function formatPeriod(startIso, endIso, locale) {
  if (!startIso || !endIso) return '—';
  const start = new Date(startIso);
  const end = new Date(endIso);
  if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime())) return '—';
  return `${start.toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' })} — ${end.toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' })}`;
}

function reportPayload(form) {
  return {
    incident_ids: form.incidentIds,
    start_date: form.startDate ? new Date(form.startDate).toISOString() : null,
    end_date: form.endDate ? new Date(form.endDate).toISOString() : null,
    severities: form.severities,
    sources: form.sources,
    scope: form.scope,
    language: form.language,
    title: form.title.trim() || null,
  };
}

function SeverityBadge({ severity }) {
  const { t } = useLanguage();
  const key = String(severity || '').toLowerCase();
  return (
    <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${SEVERITY_BADGE[key] || 'bg-line/40 text-muted border-line'}`}>
      {t(SEVERITY_LABEL[key] || key)}
    </span>
  );
}

function FormSection({ icon: Icon, title, description, children }) {
  return (
    <section className="rounded-2xl border border-line bg-surface/80 p-4 shadow-card">
      <div className="mb-3 flex items-start gap-2.5">
        {Icon ? (
          <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-accent/10 text-accent">
            <Icon className="h-4 w-4" aria-hidden="true" />
          </span>
        ) : null}
        <div className="min-w-0">
          <h3 className="text-sm font-bold text-content">{title}</h3>
          {description ? <p className="mt-0.5 text-xs text-dim">{description}</p> : null}
        </div>
      </div>
      {children}
    </section>
  );
}

function Segmented({ options, value, onChange, ariaLabel }) {
  return (
    <div role="group" aria-label={ariaLabel} className="flex rounded-xl border border-line bg-canvas p-1">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          onClick={() => onChange(option.value)}
          aria-pressed={value === option.value}
          className={`flex-1 rounded-lg px-2 py-1.5 text-xs font-semibold transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
            value === option.value
              ? 'bg-accent/15 text-accent shadow-sm'
              : 'text-muted hover:text-content'
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

function ScopeCard({ active, title, description, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={active}
      className={`flex w-full items-start gap-2.5 rounded-xl border p-3 text-start transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
        active
          ? 'border-accent bg-accent/10'
          : 'border-line bg-canvas/60 hover:border-line-strong'
      }`}
    >
      <span
        className={`mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border ${
          active ? 'border-accent bg-accent text-white' : 'border-line-strong'
        }`}
        aria-hidden="true"
      >
        {active ? <Check className="h-3 w-3" /> : null}
      </span>
      <span className="min-w-0">
        <span className={`block text-xs font-semibold ${active ? 'text-accent' : 'text-content'}`}>{title}</span>
        <span className="mt-0.5 block text-[11px] leading-4 text-dim">{description}</span>
      </span>
    </button>
  );
}

function CheckRow({ checked, onChange, label, meta, badge }) {
  return (
    <label className="flex cursor-pointer items-center gap-2.5 rounded-lg px-2 py-1.5 text-xs transition-colors hover:bg-canvas/70">
      <input
        type="checkbox"
        className="custom-checkbox h-4 w-4 shrink-0"
        checked={checked}
        onChange={(event) => onChange(event.target.checked)}
      />
      <span className="min-w-0 flex-1 truncate text-secondary">{label}</span>
      {badge}
      {meta ? <span className="shrink-0 font-mono text-[10px] text-dim">{meta}</span> : null}
    </label>
  );
}

function KpiCard({ label, value, tone = 'text-content' }) {
  return (
    <div className="rounded-xl border border-line bg-canvas/60 px-3 py-2.5">
      <p className="text-[10px] font-medium uppercase tracking-wide text-dim">{label}</p>
      <p className={`mt-0.5 text-xl font-bold tabular-nums ${tone}`}>{value}</p>
    </div>
  );
}

function EmptyPreview({ message }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-line px-4 py-10 text-center">
      <FileText className="h-8 w-8 text-dim" aria-hidden="true" />
      <p className="text-sm text-muted">{message}</p>
    </div>
  );
}

function LineChart({ data }) {
  const { t } = useLanguage();
  const palette = useChartColors();
  if (!data || data.length === 0) {
    return <div className="flex h-full items-center justify-center text-sm text-dim">{t('لا توجد بيانات')}</div>;
  }

  const max = Math.max(...data.map((d) => Number(d.count) || 0), 1);
  const w = 500;
  const h = 150;
  const margin = 20;
  const points = data.map((d, i) => {
    const count = Number(d.count) || 0;
    const x = data.length === 1 ? w / 2 : margin + (i / (data.length - 1)) * (w - 2 * margin);
    const y = h - margin - (count / max) * (h - 2 * margin);
    return { ...d, count, x, y };
  });
  const pathD = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ');

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-full w-full" role="img" aria-label={t('اتجاه الحوادث الأمنية')}>
      <defs>
        <linearGradient id="lineGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor={palette.accent} stopOpacity="0.2" />
          <stop offset="100%" stopColor={palette.accent} stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`${pathD} L ${points[points.length - 1].x} ${h - margin} L ${points[0].x} ${h - margin} Z`} fill="url(#lineGrad)" />
      <path d={pathD} fill="none" stroke={palette.accent} strokeWidth="2" />
      {points.map((p, i) => (
        <g key={`${p.date}-${i}`}>
          <circle cx={p.x} cy={p.y} r="3" fill={palette.accent} />
          <text x={p.x} y={h - 5} textAnchor="middle" fill={palette.dim} fontSize="10">
            {String(p.date ?? '').slice(5)}
          </text>
        </g>
      ))}
    </svg>
  );
}

function BarChart({ data }) {
  const { t } = useLanguage();
  const palette = useChartColors();
  if (!data || data.length === 0) {
    return <div className="flex h-full items-center justify-center text-sm text-dim">{t('لا توجد بيانات')}</div>;
  }

  const max = Math.max(...data.map((d) => Number(d.count) || 0), 1);
  const w = 500;
  const h = 150;
  const margin = 20;
  const barW = Math.max(2, (w - 2 * margin) / data.length - 5);

  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="h-full w-full" role="img" aria-label={t('توزيع مصادر التهديد')}>
      {data.map((d, i) => {
        const barH = ((Number(d.count) || 0) / max) * (h - 2 * margin);
        const x = margin + i * ((w - 2 * margin) / data.length);
        const y = h - margin - barH;
        return (
          <g key={`${d.ip}-${i}`}>
            <rect x={x} y={y} width={barW} height={barH} fill={palette.accent} rx="2" opacity="0.8" />
            <text x={x + barW / 2} y={h - 5} textAnchor="middle" fill={palette.dim} fontSize="10">
              {d.ip ?? ''}
            </text>
          </g>
        );
      })}
    </svg>
  );
}

export default function ReportsAnalytics() {
  const { t, lang, locale } = useLanguage();
  const [tab, setTab] = useState('builder');

  const [incidents, setIncidents] = useState([]);
  const [logSources, setLogSources] = useState([]);
  const [optionsLoading, setOptionsLoading] = useState(true);
  const [optionsError, setOptionsError] = useState(null);
  const [incidentSearch, setIncidentSearch] = useState('');

  const [incidentIds, setIncidentIds] = useState([]);
  const [severities, setSeverities] = useState([]);
  const [selectedSources, setSelectedSources] = useState([]);
  const [scope, setScope] = useState('full');
  const [language, setLanguage] = useState(lang === 'en' ? 'en' : 'ar');
  const [startDate, setStartDate] = useState(() => toLocalInput(daysAgo(30)));
  const [endDate, setEndDate] = useState(() => toLocalInput(new Date()));
  const [title, setTitle] = useState('');

  const [preview, setPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(true);
  const [previewError, setPreviewError] = useState(null);
  const [downloading, setDownloading] = useState(null);
  const [downloadError, setDownloadError] = useState(null);
  const [downloadNote, setDownloadNote] = useState(null);

  const [trend, setTrend] = useState([]);
  const [sources, setSources] = useState([]);
  const [analyticsLoading, setAnalyticsLoading] = useState(true);
  const [analyticsError, setAnalyticsError] = useState(null);
  const [exportingJson, setExportingJson] = useState(false);

  const form = useMemo(
    () => ({ incidentIds, severities, sources: selectedSources, scope, language, startDate, endDate, title }),
    [incidentIds, severities, selectedSources, scope, language, startDate, endDate, title]
  );
  const requestBody = useMemo(() => reportPayload(form), [form]);
  const requestKey = JSON.stringify(requestBody);

  const dateError = useMemo(() => {
    if (!startDate || !endDate) return null;
    return new Date(startDate).getTime() > new Date(endDate).getTime() ? t('تاريخ البداية يجب أن يسبق تاريخ النهاية') : null;
  }, [startDate, endDate, t]);

  useEffect(() => {
    let cancelled = false;
    const load = async () => {
      setOptionsLoading(true);
      setOptionsError(null);
      const [incidentsResult, sourcesResult] = await Promise.allSettled([
        api.listIncidents('?limit=100'),
        api.getReportLogSources(),
      ]);
      if (cancelled) return;
      if (incidentsResult.status === 'fulfilled') {
        setIncidents(incidentsResult.value.items || []);
      } else {
        setOptionsError(t('تعذّر تحميل قائمة الحوادث'));
      }
      if (sourcesResult.status === 'fulfilled') {
        setLogSources(sourcesResult.value.sources || []);
      }
      setOptionsLoading(false);
    };
    void load();
    return () => {
      cancelled = true;
    };
  }, [t]);

  useEffect(() => {
    if (dateError) {
      setPreviewError(dateError);
      setPreview(null);
      return undefined;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setPreviewLoading(true);
      setPreviewError(null);
      try {
        const result = await api.previewReport({ ...requestBody, format: 'pdf' }, controller.signal);
        setPreview(result);
      } catch (error) {
        if (!controller.signal.aborted) {
          setPreviewError(error instanceof Error ? error.message : t('تعذّر إنشاء معاينة التقرير'));
          setPreview(null);
        }
      } finally {
        if (!controller.signal.aborted) setPreviewLoading(false);
      }
    }, 400);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
    // requestKey captures every report filter that affects the preview.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey, dateError, t]);

  useEffect(() => {
    let cancelled = false;
    const loadAnalytics = async () => {
      setAnalyticsLoading(true);
      setAnalyticsError(null);
      try {
        const [trendResult, sourcesResult] = await Promise.all([
          api.getIncidentTrend(),
          api.getThreatSources(),
        ]);
        if (!cancelled) {
          setTrend(trendResult.trend || []);
          setSources(sourcesResult.sources || []);
        }
      } catch {
        if (!cancelled) setAnalyticsError(t('تعذّر تحميل بيانات التحليلات'));
      } finally {
        if (!cancelled) setAnalyticsLoading(false);
      }
    };
    void loadAnalytics();
    return () => {
      cancelled = true;
    };
  }, [t]);

  const toggleIn = useCallback((list, value, setter) => {
    setter(list.includes(value) ? list.filter((item) => item !== value) : [...list, value]);
  }, []);

  const setPreset = (days) => {
    setStartDate(toLocalInput(daysAgo(days)));
    setEndDate(toLocalInput(new Date()));
  };

  const filteredIncidents = useMemo(() => {
    const needle = incidentSearch.trim().toLowerCase();
    if (!needle) return incidents;
    return incidents.filter(
      (incident) =>
        incident.title.toLowerCase().includes(needle) ||
        incident.id.toLowerCase().includes(needle) ||
        String(incident.severity).toLowerCase().includes(needle)
    );
  }, [incidents, incidentSearch]);

  const handleDownload = async (format) => {
    if (dateError) {
      setDownloadError(dateError);
      return;
    }
    setDownloading(format);
    setDownloadError(null);
    setDownloadNote(null);
    try {
      const { blob, filename } = await api.downloadReport({ ...requestBody, format });
      const safeName = /\.[a-z0-9]+$/i.test(filename) ? filename : `${filename}.${format}`;
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = safeName;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
      setDownloadNote(`${t('تم تنزيل التقرير')} — ${safeName}`);
    } catch (error) {
      setDownloadError(error instanceof Error ? error.message : t('تعذّر إنشاء ملف التقرير'));
    } finally {
      setDownloading(null);
    }
  };

  const handleExportJson = async () => {
    setExportingJson(true);
    setAnalyticsError(null);
    try {
      const { blob, filename } = await api.downloadReport({ ...requestBody, format: 'json' });
      const safeName = /\.json$/i.test(filename) ? filename : `${filename}.json`;
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = safeName;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 5000);
      setDownloadNote(`${t('تم تصدير التقرير')} · ${safeName}`);
    } catch (error) {
      setAnalyticsError(error instanceof Error ? error.message : t('تعذّر تصدير البيانات'));
    } finally {
      setExportingJson(false);
    }
  };

  const summary = preview?.summary;
  const criticalPlusHigh = summary ? summary.critical + summary.high : 0;
  const activeFilterCount =
    incidentIds.length + severities.length + selectedSources.length + (title.trim() ? 1 : 0);

  return (
    <div className="space-y-5 animate-fade-in">
      <div className="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <h1 className="text-2xl font-bold text-content">{t('التقارير والتحليلات')}</h1>
            <span className="rounded-full border border-accent/30 bg-accent/10 px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-accent">
              SOC
            </span>
          </div>
          <p className="mt-1 text-sm text-muted">{t('تقارير تحقيقات احترافية بالعربية والإنجليزية بصيغ PDF وWord')}</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setTab('builder')}
            aria-pressed={tab === 'builder'}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-colors ${
              tab === 'builder'
                ? 'border-accent bg-accent/10 text-accent'
                : 'border-line bg-surface text-muted hover:text-content'
            }`}
          >
            <FileText className="h-3.5 w-3.5" />
            {t('منشئ التقرير')}
          </button>
          <button
            type="button"
            onClick={() => setTab('analytics')}
            aria-pressed={tab === 'analytics'}
            className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-semibold transition-colors ${
              tab === 'analytics'
                ? 'border-accent bg-accent/10 text-accent'
                : 'border-line bg-surface text-muted hover:text-content'
            }`}
          >
            <BarChart3 className="h-3.5 w-3.5" />
            {t('التحليلات')}
          </button>
        </div>
      </div>

      {tab === 'analytics' ? (
        <div className="space-y-5">
          <div className="flex justify-end">
            <button
              type="button"
              onClick={handleExportJson}
              disabled={exportingJson}
              className="inline-flex items-center gap-2 rounded-xl bg-accent-strong px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-accent-strong/90 disabled:opacity-50"
            >
              {exportingJson ? <Loader2 className="h-4 w-4 animate-spin" /> : <Download className="h-4 w-4" />}
              {t('تصدير التقرير بصيغة JSON')}
            </button>
          </div>
          {downloadNote ? <p role="status" className="text-xs text-success">{downloadNote}</p> : null}
          {analyticsError ? (
            <div className="flex items-center gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-sm text-danger">
              <AlertCircle className="h-4 w-4" /> {analyticsError}
            </div>
          ) : null}
          <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
            <div className="card glass space-y-4 rounded-2xl p-6 shadow-card">
              <h3 className="flex items-center gap-2 text-lg font-bold text-content">
                <BarChart3 className="h-5 w-5 text-accent" /> {t('اتجاه الحوادث الأمنية')}
              </h3>
              <div className="h-48 rounded-xl border border-line bg-canvas p-2">
                {analyticsLoading ? (
                  <div className="flex h-full w-full items-center justify-center">
                    <Loader2 className="h-8 w-8 animate-spin text-accent" />
                  </div>
                ) : (
                  <LineChart data={trend} />
                )}
              </div>
            </div>
            <div className="card glass space-y-4 rounded-2xl p-6 shadow-card">
              <h3 className="flex items-center gap-2 text-lg font-bold text-content">
                <Filter className="h-5 w-5 text-accent" /> {t('توزيع مصادر التهديد')}
              </h3>
              <div className="h-48 rounded-xl border border-line bg-canvas p-2">
                {analyticsLoading ? (
                  <div className="flex h-full w-full items-center justify-center">
                    <Loader2 className="h-8 w-8 animate-spin text-accent" />
                  </div>
                ) : (
                  <BarChart data={sources} />
                )}
              </div>
            </div>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
          {/* Builder */}
          <div className="space-y-4 xl:col-span-5">
            <FormSection icon={Layers} title={t('نطاق التقرير')} description={t('حدد مستوى التفاصيل المطلوب في الملف النهائي')}>
              <div className="grid grid-cols-1 gap-2">
                <ScopeCard
                  active={scope === 'executive'}
                  onClick={() => setScope('executive')}
                  title={t('تنفيذي')}
                  description={t('ملخص تنفيذي ومؤشرات رئيسية فقط')}
                />
                <ScopeCard
                  active={scope === 'technical'}
                  onClick={() => setScope('technical')}
                  title={t('تقني')}
                  description={t('يشمل الجدول الزمني وتقنيات MITRE ATT&CK')}
                />
                <ScopeCard
                  active={scope === 'full'}
                  onClick={() => setScope('full')}
                  title={t('شامل')}
                  description={t('كل التفاصيل بما فيها إجراءات الاستجابة')}
                />
              </div>
            </FormSection>

            <FormSection icon={Globe2} title={t('لغة التقرير')} description={t('يدعم العربية والإنجليزية والنسخة ثنائية اللغة')}>
              <Segmented
                ariaLabel={t('لغة التقرير')}
                value={language}
                onChange={setLanguage}
                options={[
                  { value: 'ar', label: t('العربية') },
                  { value: 'en', label: 'English' },
                  { value: 'bilingual', label: t('عربي + إنجليزي') },
                ]}
              />
            </FormSection>

            <FormSection icon={Calendar} title={t('الفترة الزمنية')} description={t('تُطبق على الحوادث والأحداث ضمن التقرير')}>
              <div className="mb-2 flex flex-wrap gap-1.5">
                {[7, 30, 90].map((days) => (
                  <button
                    key={days}
                    type="button"
                    onClick={() => setPreset(days)}
                    className="rounded-lg border border-line bg-canvas px-2 py-1 text-[11px] text-muted transition-colors hover:border-accent/50 hover:text-accent"
                  >
                    {t('آخر')} {days} {t('يوم')}
                  </button>
                ))}
              </div>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                <label className="space-y-1 text-[11px] text-dim">
                  <span>{t('من')}</span>
                  <input
                    type="datetime-local"
                    value={startDate}
                    onChange={(event) => setStartDate(event.target.value)}
                    className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-content focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent"
                  />
                </label>
                <label className="space-y-1 text-[11px] text-dim">
                  <span>{t('إلى')}</span>
                  <input
                    type="datetime-local"
                    value={endDate}
                    onChange={(event) => setEndDate(event.target.value)}
                    className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-content focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent"
                  />
                </label>
              </div>
              {dateError ? <p className="mt-2 text-[11px] text-danger">{dateError}</p> : null}
            </FormSection>

            <FormSection icon={ListFilter} title={t('الحوادث')} description={t('اتركها فارغة لتضمين كل الحوادث المطابقة للفلاتر')}>
              <div className="relative mb-2">
                <Search className="pointer-events-none absolute end-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-dim" />
                <input
                  type="search"
                  value={incidentSearch}
                  onChange={(event) => setIncidentSearch(event.target.value)}
                  placeholder={t('ابحث بالعنوان أو المعرّف...')}
                  className="w-full rounded-lg border border-line bg-canvas py-1.5 pe-8 ps-2.5 text-xs text-content focus:border-accent focus:outline-none"
                />
              </div>
              {incidentIds.length > 0 ? (
                <div className="mb-2 flex items-center justify-between text-[11px] text-accent">
                  <span>{incidentIds.length} {t('حادثة محددة')}</span>
                  <button type="button" onClick={() => setIncidentIds([])} className="underline hover:text-accent-soft">
                    {t('مسح التحديد')}
                  </button>
                </div>
              ) : null}
              <div className="max-h-44 space-y-0.5 overflow-y-auto pe-1">
                {optionsLoading ? (
                  <div className="flex items-center gap-2 py-4 text-xs text-dim">
                    <Loader2 className="h-4 w-4 animate-spin" /> {t('جارٍ التحميل...')}
                  </div>
                ) : optionsError ? (
                  <p className="py-2 text-xs text-danger">{optionsError}</p>
                ) : filteredIncidents.length === 0 ? (
                  <p className="py-3 text-xs text-dim">{t('لا توجد حوادث')}</p>
                ) : (
                  filteredIncidents.map((incident) => (
                    <CheckRow
                      key={incident.id}
                      checked={incidentIds.includes(incident.id)}
                      onChange={() => toggleIn(incidentIds, incident.id, setIncidentIds)}
                      label={`${incident.id.slice(0, 8).toUpperCase()} — ${incident.title}`}
                      badge={<SeverityBadge severity={incident.severity} />}
                    />
                  ))
                )}
              </div>
            </FormSection>

            <FormSection icon={ShieldAlert} title={t('الخطورة')} description={t('اتركها فارغة لتضمين كل المستويات')}>
              <div className="grid grid-cols-2 gap-1">
                {SEVERITY_ORDER.map((severity) => (
                  <CheckRow
                    key={severity}
                    checked={severities.includes(severity)}
                    onChange={() => toggleIn(severities, severity, setSeverities)}
                    label={t(SEVERITY_LABEL[severity])}
                  />
                ))}
              </div>
            </FormSection>

            <FormSection icon={Filter} title={t('مصادر السجلات')} description={t('اتركها فارغة لتضمين كل المصادر المتاحة')}>
              <div className="max-h-36 space-y-0.5 overflow-y-auto pe-1">
                {optionsLoading ? (
                  <div className="flex items-center gap-2 py-3 text-xs text-dim">
                    <Loader2 className="h-4 w-4 animate-spin" /> {t('جارٍ التحميل...')}
                  </div>
                ) : logSources.length === 0 ? (
                  <p className="py-2 text-xs text-dim">{t('لا توجد مصادر سجلات')}</p>
                ) : (
                  logSources.map((source) => (
                    <CheckRow
                      key={source}
                      checked={selectedSources.includes(source)}
                      onChange={() => toggleIn(selectedSources, source, setSelectedSources)}
                      label={source}
                    />
                  ))
                )}
              </div>
            </FormSection>

            <FormSection icon={FileText} title={t('تفاصيل إضافية')}>
              <label className="space-y-1 text-[11px] text-dim">
                <span>{t('عنوان التقرير (اختياري)')}</span>
                <input
                  type="text"
                  value={title}
                  maxLength={120}
                  onChange={(event) => setTitle(event.target.value)}
                  placeholder={t('استخدم العنوان الافتراضي')}
                  className="w-full rounded-lg border border-line bg-canvas px-2.5 py-1.5 text-xs text-content focus:border-accent focus:outline-none"
                />
              </label>
            </FormSection>
          </div>

          {/* Preview */}
          <div className="space-y-4 xl:col-span-7">
            <div className="overflow-hidden rounded-2xl border border-line bg-surface shadow-card">
              <div className="flex flex-col gap-3 border-b border-line bg-surface-alt/70 px-4 py-3 sm:flex-row sm:items-center sm:justify-between">
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <FileText className="h-4 w-4 shrink-0 text-accent" />
                    <h2 className="truncate text-sm font-bold text-content">{t('معاينة التقرير')}</h2>
                    {previewLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin text-accent" /> : null}
                  </div>
                  <p className="mt-0.5 text-[11px] text-dim">
                    {t('تُحدّث المعاينة تلقائياً عند تغيير الفلاتر')}
                    {activeFilterCount > 0 ? ` — ${activeFilterCount} ${t('فلتر نشط')}` : ''}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    onClick={() => handleDownload('pdf')}
                    disabled={Boolean(downloading) || previewLoading || Boolean(dateError)}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-accent-strong px-3 py-2 text-xs font-semibold text-white transition-colors hover:bg-accent-strong/90 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {downloading === 'pdf' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                    PDF
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownload('docx')}
                    disabled={Boolean(downloading) || previewLoading || Boolean(dateError)}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-accent/40 bg-accent/10 px-3 py-2 text-xs font-semibold text-accent transition-colors hover:bg-accent/20 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {downloading === 'docx' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                    Word
                  </button>
                </div>
              </div>

              {downloadNote ? (
                <div className="flex items-center gap-2 border-b border-success/20 bg-success/10 px-4 py-2 text-xs text-success">
                  <Check className="h-3.5 w-3.5" /> {downloadNote}
                </div>
              ) : null}
              {downloadError ? (
                <div className="flex items-center gap-2 border-b border-danger/20 bg-danger/10 px-4 py-2 text-xs text-danger">
                  <AlertCircle className="h-3.5 w-3.5" /> {downloadError}
                </div>
              ) : null}

              <div className="p-4">
                {previewError ? (
                  <div className="flex items-start gap-2 rounded-xl border border-danger/30 bg-danger/10 p-3 text-xs text-danger">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> {previewError}
                  </div>
                ) : !preview && previewLoading ? (
                  <div className="space-y-3">
                    <div className="h-20 skeleton" />
                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      <div className="h-14 skeleton" />
                      <div className="h-14 skeleton" />
                      <div className="h-14 skeleton" />
                      <div className="h-14 skeleton" />
                    </div>
                    <div className="h-32 skeleton" />
                  </div>
                ) : !preview ? (
                  <EmptyPreview message={t('اضبط الفلاتر لإنشاء معاينة')} />
                ) : (
                  <div className="space-y-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <h3 className="text-base font-bold text-content">{preview.title}</h3>
                        <p className="mt-0.5 text-[11px] text-dim">
                          {t('الفترة')}: {formatPeriod(preview.period_start, preview.period_end, locale)}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <span className="rounded-full border border-line bg-canvas px-2 py-0.5 text-[10px] font-semibold text-muted">
                          {t(preview.scope === 'executive' ? 'تنفيذي' : preview.scope === 'technical' ? 'تقني' : 'شامل')}
                        </span>
                        <span className="rounded-full border border-line bg-canvas px-2 py-0.5 text-[10px] font-semibold text-muted">
                          {preview.language === 'ar' ? t('العربية') : preview.language === 'en' ? 'English' : t('عربي + إنجليزي')}
                        </span>
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      <KpiCard label={t('الحوادث')} value={summary.incidents} />
                      <KpiCard label={t('الأحداث')} value={summary.events} />
                      <KpiCard
                        label={t('حرجة وعالية')}
                        value={criticalPlusHigh}
                        tone={criticalPlusHigh > 0 ? 'text-danger' : 'text-success'}
                      />
                      <KpiCard label={t('متوسط الخطورة')} value={summary.avg_risk_score} tone="text-warning" />
                    </div>

                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] text-dim">{t('مصادر السجلات')}:</span>
                      {summary.log_sources.length > 0 ? (
                        summary.log_sources.map((source) => (
                          <span key={source} className="rounded-full border border-accent/30 bg-accent/10 px-2 py-0.5 text-[10px] font-semibold text-accent">
                            {source}
                          </span>
                        ))
                      ) : (
                        <span className="text-[11px] text-dim">—</span>
                      )}
                    </div>

                    <div>
                      <div className="mb-1.5 flex items-center justify-between">
                        <h4 className="text-xs font-bold text-content">{t('الحوادث المشمولة')}</h4>
                        <span className="font-mono text-[10px] text-dim">#{preview.report_id.slice(0, 8).toUpperCase()}</span>
                      </div>
                      {preview.incidents.length === 0 ? (
                        <p className="rounded-xl border border-dashed border-line p-4 text-center text-xs text-muted">
                          {t('لا توجد حوادث مطابقة للفلاتر المحددة')}
                        </p>
                      ) : (
                        <div className="overflow-x-auto rounded-xl border border-line">
                          <table className="w-full min-w-[560px] text-start text-xs">
                            <thead className="bg-surface-alt text-[10px] uppercase tracking-wide text-dim">
                              <tr>
                                <th className="px-2.5 py-2 font-semibold">{t('المعرّف')}</th>
                                <th className="px-2.5 py-2 font-semibold">{t('العنوان')}</th>
                                <th className="px-2.5 py-2 font-semibold">{t('الخطورة')}</th>
                                <th className="px-2.5 py-2 font-semibold">{t('درجة الخطورة')}</th>
                                <th className="px-2.5 py-2 font-semibold">{t('الحالة')}</th>
                                <th className="px-2.5 py-2 font-semibold">{t('الأحداث')}</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-line/70">
                              {preview.incidents.slice(0, 6).map((incident) => (
                                <tr key={incident.id} className="hover:bg-canvas/50">
                                  <td className="px-2.5 py-2 font-mono text-[10px] text-dim">{incident.id.slice(0, 8).toUpperCase()}</td>
                                  <td className="max-w-[240px] truncate px-2.5 py-2 font-medium text-content" title={incident.title}>
                                    {incident.title}
                                  </td>
                                  <td className="px-2.5 py-2"><SeverityBadge severity={incident.severity} /></td>
                                  <td className="px-2.5 py-2 font-mono font-semibold text-content">{incident.risk_score}</td>
                                  <td className="px-2.5 py-2 text-[11px] text-muted">{t(STATUS_LABEL[incident.status] || incident.status)}</td>
                                  <td className="px-2.5 py-2 font-mono text-muted">{incident.event_count}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                      {preview.incidents.length > 6 ? (
                        <p className="mt-1 text-[10px] text-dim">+{preview.incidents.length - 6} {t('حادثة إضافية في الملف')}</p>
                      ) : null}
                    </div>

                    <div>
                      <h4 className="mb-1.5 text-xs font-bold text-content">{t('أحدث الأحداث')}</h4>
                      {preview.timeline.length === 0 ? (
                        <p className="rounded-xl border border-dashed border-line p-4 text-center text-xs text-muted">
                          {t('لا توجد أحداث في هذه الفترة')}
                        </p>
                      ) : (
                        <div className="overflow-x-auto rounded-xl border border-line">
                          <table className="w-full min-w-[520px] text-start text-xs">
                            <thead className="bg-surface-alt text-[10px] uppercase tracking-wide text-dim">
                              <tr>
                                <th className="px-2.5 py-2 font-semibold">{t('الوقت')}</th>
                                <th className="px-2.5 py-2 font-semibold">{t('القاعدة')}</th>
                                <th className="px-2.5 py-2 font-semibold">{t('الوصف')}</th>
                                <th className="px-2.5 py-2 font-semibold">{t('المصدر')}</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-line/70">
                              {preview.timeline.slice(0, 5).map((event, index) => (
                                <tr key={`${event.rule_id}-${index}`} className="hover:bg-canvas/50">
                                  <td className="whitespace-nowrap px-2.5 py-2 font-mono text-[10px] text-dim">
                                    {new Date(event.occurred_at).toLocaleString(locale, { dateStyle: 'short', timeStyle: 'short' })}
                                  </td>
                                  <td className="px-2.5 py-2 font-mono text-[10px] text-muted">{event.rule_id}</td>
                                  <td className="max-w-[260px] truncate px-2.5 py-2 text-content" title={event.description}>
                                    {event.description}
                                  </td>
                                  <td className="px-2.5 py-2 text-[11px] text-muted">{event.source}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      )}
                      {preview.events_truncated ? (
                        <p className="mt-1 text-[10px] text-dim">{t('يعرض الملف أحدث الأحداث فقط.')}</p>
                      ) : null}
                    </div>

                    {preview.techniques.length > 0 ? (
                      <div>
                        <h4 className="mb-1.5 flex items-center gap-1.5 text-xs font-bold text-content">
                          <Sparkles className="h-3.5 w-3.5 text-accent" /> {t('تقنيات MITRE ATT&CK')}
                        </h4>
                        <div className="flex flex-wrap gap-1.5">
                          {preview.techniques.slice(0, 8).map((technique) => (
                            <span
                              key={`${technique.incident_id}-${technique.technique_id}`}
                              className="inline-flex items-center gap-1 rounded-full border border-purple/30 bg-purple/10 px-2 py-0.5 text-[10px] font-medium text-purple"
                              title={technique.technique_name}
                            >
                              {technique.technique_id} · {Math.round(technique.confidence * 100)}%
                            </span>
                          ))}
                        </div>
                      </div>
                    ) : null}

                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3 text-[10px] text-dim">
                      <span className="inline-flex items-center gap-1">
                        <RefreshCw className="h-3 w-3" /> {t('آخر تحديث للمعاينة')}: {new Date(preview.generated_at).toLocaleTimeString(locale)}
                      </span>
                      <span>{t('ملف PDF أو Word جاهز للتنزيل')}</span>
                    </div>
                  </div>
                )}
              </div>
            </div>

            <div className="rounded-2xl border border-line bg-surface/70 p-4">
              <h3 className="mb-2 text-xs font-bold text-content">{t('ماذا يتضمن الملف؟')}</h3>
              <div className="grid grid-cols-1 gap-2 text-[11px] text-muted sm:grid-cols-2">
                <p className="flex items-start gap-1.5"><ChevronDown className="mt-0.5 h-3 w-3 shrink-0 text-accent" /> {t('غلاف مؤسسي وترويسة وتذييل مع ترقيم الصفحات')}</p>
                <p className="flex items-start gap-1.5"><ChevronDown className="mt-0.5 h-3 w-3 shrink-0 text-accent" /> {t('ملخص تنفيذي ومؤشرات خطورة قابلة للقراءة')}</p>
                <p className="flex items-start gap-1.5"><ChevronDown className="mt-0.5 h-3 w-3 shrink-0 text-accent" /> {t('جداول الحوادث والأحداث وتقنيات ATT&CK')}</p>
                <p className="flex items-start gap-1.5"><ChevronDown className="mt-0.5 h-3 w-3 shrink-0 text-accent" /> {t('تشكيل عربي صحيح واتجاه RTL في PDF وWord')}</p>
                <p className="flex items-start gap-1.5"><ChevronDown className="mt-0.5 h-3 w-3 shrink-0 text-accent" /> {t('Word قابل للتعديل بالكامل مع حقول الصفحات')}</p>
                <p className="flex items-start gap-1.5"><ChevronDown className="mt-0.5 h-3 w-3 shrink-0 text-accent" /> {t('تنزيل فوري دون تخزين نسخة على الخادم')}</p>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
