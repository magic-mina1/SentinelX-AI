import React, { useCallback, useEffect, useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { api } from '@/services/api';
import { CheckCircle2, XCircle } from 'lucide-react';

export default function ResponseCenter() {
  const { t } = useLanguage();
  const [actions, setActions] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const res = await api.listResponseActions('?limit=50');
      setActions(res.items || []);
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const decide = async (id, kind) => {
    setBusyId(id);
    setError('');
    try {
      if (kind === 'approved') await api.approveResponseAction(id);
      else await api.rejectResponseAction(id);
      await load();
    } catch (e) {
      setError(String(e.message || e));
    } finally {
      setBusyId('');
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-content">{t('مركز الاستجابة')}</h1>
        <p className="text-muted text-sm">{t('مراجعة واعتماد الإجراءات المقترحة من قبل الذكاء الاصطناعي (Human-in-the-Loop)')}</p>
      </div>

      {error && <p className="text-sm text-danger">{t('تعذّر تحميل البيانات')} — {error}</p>}

      <div className="space-y-4">
        {loading ? (
          <p className="text-sm text-muted">{t('جارٍ التحميل...')}</p>
        ) : actions.length === 0 ? (
          <p className="text-sm text-muted text-center py-8">{t('لا توجد إجراءات استجابة بانتظار الاعتماد')}</p>
        ) : actions.map((act) => (
          <div key={act.id} className="card p-5 glass rounded-2xl shadow-card flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-3 flex-wrap">
                <span className="text-xs font-mono text-accent">{act.id.slice(0, 8)}</span>
                <span className="text-xs text-dim font-mono">{act.incident_id.slice(0, 8)}</span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${act.priority === 'critical' || act.priority === 'high' ? 'bg-danger/10 text-danger' : 'bg-warning/10 text-warning'}`}>
                  {act.priority}
                </span>
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-surface border border-line text-muted">{act.approval_status}</span>
              </div>
              <h3 className="text-lg font-bold text-content">{act.action_type}</h3>
              <p className="text-sm text-muted">{act.description}</p>
              <p className="text-xs text-dim">{t('المخاطر التشغيلية:')} {act.operational_risk}</p>
              <p className="text-xs font-mono text-dim">{new Date(act.created_at).toLocaleString()}</p>
            </div>

            <div className="flex items-center gap-3">
              {act.approval_status === 'pending' ? (
                <>
                  <button disabled={busyId === act.id} onClick={() => void decide(act.id, 'approved')} className="flex items-center gap-1 px-4 py-2 bg-success text-white rounded-xl text-sm font-medium hover:bg-success-strong transition-colors disabled:opacity-50">
                    <CheckCircle2 className="w-4 h-4" /> {t('اعتماد وتنفيذ')}
                  </button>
                  <button disabled={busyId === act.id} onClick={() => void decide(act.id, 'rejected')} className="flex items-center gap-1 px-4 py-2 bg-surface border border-line text-danger rounded-xl text-sm font-medium hover:bg-danger/10 transition-colors disabled:opacity-50">
                    <XCircle className="w-4 h-4" /> {t('رفض')}
                  </button>
                </>
              ) : (
                <span className={`px-3 py-1 rounded-xl text-xs font-bold ${act.approval_status === 'approved' ? 'bg-success/10 text-success' : 'bg-danger/10 text-danger'}`}>
                  {act.approval_status === 'approved' ? t('تم الاعتماد والتنفيذ') : t('مرفوض')}
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
