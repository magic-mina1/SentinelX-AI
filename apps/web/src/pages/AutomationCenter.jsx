import React, { useEffect, useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { api } from '@/services/api';
import { Zap } from 'lucide-react';

export default function AutomationCenter() {
  const { t } = useLanguage();
  const [status, setStatus] = useState(null);
  const [runs, setRuns] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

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

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-content">{t('مركز الأتمتة (n8n Workflows)')}</h1>
        <p className="text-muted text-sm">{t('مراقبة وتشغيل مسارات العمل الآلية المتكاملة مع FastAPI')}</p>
      </div>

      {error && <p className="text-sm text-danger">{t('تعذّر تحميل البيانات')} — {error}</p>}

      {status && !status.configured && (
        <div className="card p-5 glass rounded-2xl shadow-card border border-warning/40 bg-warning/5">
          <p className="text-sm font-semibold text-warning flex items-center gap-2"><Zap className="w-4 h-4" /> {t('n8n غير متصل — قم بتكوين N8N_WEBHOOK_BASE_URL')}</p>
          <p className="text-xs text-muted mt-1">{status.reason}</p>
          <p className="text-xs text-muted mt-2">{runs.length} {t('تشغيل مسجل في قاعدة البيانات')}</p>
        </div>
      )}

      {status?.configured && (
        <p className="text-sm text-success">{t('n8n متصل')} — {status.reason}</p>
      )}

      <div className="space-y-4">
        {loading ? (
          <p className="text-sm text-muted">{t('جارٍ التحميل...')}</p>
        ) : runs.length === 0 ? (
          <p className="text-sm text-muted text-center py-8">{t('لا توجد تشغيلات أتمتة مسجلة بعد')}</p>
        ) : runs.map((run) => (
          <div key={run.id} className="card p-5 glass rounded-2xl shadow-card flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-3">
                <span className="font-mono text-accent text-sm">{run.workflow_name}</span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${run.status === 'succeeded' ? 'bg-success/10 text-success' : run.status === 'failed' ? 'bg-danger/10 text-danger' : 'bg-warning/10 text-warning'}`}>{run.status}</span>
              </div>
              <p className="text-xs text-dim font-mono mt-1">{t('الحادثة:')} {run.incident_id.slice(0, 8)} · {new Date(run.triggered_at).toLocaleString()}</p>
              {run.completed_at && <p className="text-xs text-dim">{t('اكتمل:')} {new Date(run.completed_at).toLocaleString()}</p>}
            </div>
            <span className="text-xs text-dim font-mono">{run.id.slice(0, 8)}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
