import React, { useEffect, useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { api } from '@/services/api';
import { Server } from 'lucide-react';

export default function AgentsInfrastructure() {
  const { t } = useLanguage();
  const [agents, setAgents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let cancelled = false;
    api.agentsStatus().then((rows) => { if (!cancelled) setAgents(rows || []); })
      .catch((e) => { if (!cancelled) setError(String(e.message || e)); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, []);

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-content">{t('الوكلاء والبنية التحتية')}</h1>
        <p className="text-muted text-sm">{t('مراقبة صحة الوكلاء الذكيين وخدمات البنية التحتية')}</p>
      </div>

      {error && <p className="text-sm text-danger">{t('تعذّر تحميل البيانات')} — {error}</p>}

      {loading ? (
        <p className="text-sm text-muted">{t('جارٍ التحميل...')}</p>
      ) : agents.length === 0 ? (
        <p className="text-sm text-muted text-center py-8">{t('لم يتم تسجيل أي تشغيل للوكلاء بعد')}</p>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
          {agents.map((ag) => (
            <div key={ag.agent_name} className="card p-5 glass rounded-2xl shadow-card space-y-4">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 rounded-xl bg-accent/20 text-accent flex items-center justify-center">
                    <Server className="w-5 h-5" />
                  </div>
                  <div>
                    <h3 className="text-base font-bold text-content font-mono">{ag.agent_name}</h3>
                    <p className="text-xs text-dim">{ag.run_count} {t('تشغيل')}</p>
                  </div>
                </div>
                <span className={`px-2 py-0.5 rounded text-xs font-bold ${ag.last_status === 'completed' ? 'bg-success/10 text-success' : ag.last_status ? 'bg-danger/10 text-danger' : 'bg-surface border border-line text-dim'}`}>
                  {ag.last_status || t('لم يتم التشغيل بعد')}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-2 text-xs p-3 bg-canvas rounded-xl border border-line">
                <div>
                  <span className="text-dim">{t('آخر تشغيل:')}</span>
                  <span className="text-content font-mono font-bold ms-1">{ag.last_run_at ? new Date(ag.last_run_at).toLocaleString() : '—'}</span>
                </div>
                <div>
                  <span className="text-dim">{t('المدة (مللي ثانية):')}</span>
                  <span className="text-content font-mono font-bold ms-1">{ag.duration_ms ?? '—'}</span>
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
