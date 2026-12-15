import React, { useEffect, useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { api } from '@/services/api';
import { Zap } from 'lucide-react';

export default function AutomationCenter() {
  const { t, lang } = useLanguage();
  const L = (ar, en) => (lang === 'en' ? en : ar);
  const [status, setStatus] = useState(null);
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [expanded, setExpanded] = useState({});

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [st, res] = await Promise.all([api.automationStatus(), api.listAutomationRuns('?limit=50')]);
        if (cancelled) return;
        setStatus(st);
        setRuns(res.items || []);
      } catch (e) {
        if (!cancelled) setError(String(e.message || e));
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, []);

  const state = status?.state || (status?.configured ? 'configured_no_runs' : 'not_configured');

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-content">{t('مركز الأتمتة (n8n Workflows)')}</h1>
        <p className="text-muted text-sm">{t('مراقبة وتشغيل مسارات العمل الآلية المتكاملة مع FastAPI')}</p>
      </div>

      {error && <p className="text-sm text-danger">{t('تعذّر تحميل البيانات')} — {error}</p>}

      {status && state === 'not_configured' && (
        <div
          data-testid="automation-banner"
          data-state={state}
          className="card p-5 glass rounded-2xl shadow-card border border-warning/40 bg-warning/5"
        >
          <p className="text-sm font-semibold text-warning flex items-center gap-2"><Zap className="w-4 h-4" /> {L('n8n غير مهيأ', 'n8n not configured')}</p>
          <p className="text-xs text-muted mt-1">{status.reason}</p>
          <p className="text-xs text-muted mt-2">{runs.length} {t('تشغيل مسجل في قاعدة البيانات')}</p>
        </div>
      )}

      {status && state === 'configured_and_failing' && (
        <div
          data-testid="automation-banner"
          data-state={state}
          className="card p-5 glass rounded-2xl shadow-card border border-danger/40 bg-danger/5"
        >
          <p className="text-sm font-semibold text-danger flex items-center gap-2"><Zap className="w-4 h-4" /> {L('n8n مهيأ لكن التشغيلات الأخيرة فشلت', 'n8n configured but recent runs failed')}</p>
          <p className="text-xs text-muted mt-1">{status.reason}</p>
          <p className="text-xs text-muted mt-2">
            {status.recent_runs_failed ?? runs.filter((r) => r.status === 'failed').length} / {status.recent_runs_total ?? runs.length} {L('تشغيل فاشل من آخر التشغيلات', 'recent runs failed')}
          </p>
        </div>
      )}

      {status && state === 'configured_and_succeeding' && (
        <div
          data-testid="automation-banner"
          data-state={state}
          className="card p-4 glass rounded-2xl border border-success/40 bg-success/5"
        >
          <p className="text-sm font-semibold text-success flex items-center gap-2"><Zap className="w-4 h-4" /> {L('n8n متصل', 'n8n connected')}</p>
          <p className="text-xs text-muted mt-1">{status.reason}</p>
        </div>
      )}

      {status && state === 'configured_no_runs' && (
        <div
          data-testid="automation-banner"
          data-state={state}
          className="card p-4 glass rounded-2xl border border-line"
        >
          <p className="text-sm font-semibold text-content flex items-center gap-2"><Zap className="w-4 h-4" /> {L('n8n مهيأ؛ لا توجد تشغيلات بعد', 'n8n configured; no runs yet')}</p>
          <p className="text-xs text-muted mt-1">{status.reason}</p>
        </div>
      )}

      <div className="space-y-4">
        {loading ? (
          <p className="text-sm text-muted">{t('جارٍ التحميل...')}</p>
        ) : runs.length === 0 ? (
          <p className="text-sm text-muted text-center py-8">{t('لا توجد تشغيلات أتمتة مسجلة بعد')}</p>
        ) : runs.map((run) => {
          const isFailed = run.status === 'failed';
          const message = run.error_message || '';
          const isLong = message.length > 140;
          const open = !!expanded[run.id];
          const shown = open || !isLong ? message : `${message.slice(0, 140)}…`;
          return (
            <div key={run.id} data-testid="automation-run" data-status={run.status} className="card p-5 glass rounded-2xl shadow-card flex flex-col md:flex-row md:items-start justify-between gap-3">
              <div className="min-w-0">
                <div className="flex items-center gap-3 flex-wrap">
                  <span className="font-mono text-accent text-sm">{run.workflow_name}</span>
                  <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${run.status === 'succeeded' ? 'bg-success/10 text-success' : run.status === 'failed' ? 'bg-danger/10 text-danger' : 'bg-warning/10 text-warning'}`}>{run.status}</span>
                  {isFailed && run.response_status != null && (
                    <span
                      data-testid="automation-run-http-status"
                      className="px-2 py-0.5 rounded text-[10px] font-bold bg-danger/10 text-danger font-mono"
                    >
                      HTTP {run.response_status}
                    </span>
                  )}
                </div>
                <p className="text-xs text-dim font-mono mt-1">{t('الحادثة:')} {run.incident_id.slice(0, 8)} · {new Date(run.triggered_at).toLocaleString()}</p>
                {run.completed_at && <p className="text-xs text-dim">{t('اكتمل:')} {new Date(run.completed_at).toLocaleString()}</p>}
                {isFailed && shown && (
                  <div className="mt-2">
                    <p data-testid="automation-run-error" className="text-xs text-danger break-words">
                      {shown}
                    </p>
                    {isLong && (
                      <button
                        type="button"
                        onClick={() => setExpanded((cur) => ({ ...cur, [run.id]: !cur[run.id] }))}
                        className="text-xs text-accent hover:underline mt-1"
                      >
                        {open ? L('عرض أقل', 'Show less') : L('عرض المزيد', 'Show more')}
                      </button>
                    )}
                  </div>
                )}
              </div>
              <span className="text-xs text-dim font-mono">{run.id.slice(0, 8)}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
