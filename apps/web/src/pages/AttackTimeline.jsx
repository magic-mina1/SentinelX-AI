import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { useLanguage } from '@/i18n/LanguageContext';
import { api } from '@/services/api';

export default function AttackTimeline() {
  const { t, lang } = useLanguage();
  const [searchParams] = useSearchParams();
  const incidentParam = searchParams.get('incident');
  const techniqueParam = searchParams.get('technique');
  const [incidents, setIncidents] = useState([]);
  const [selectedId, setSelectedId] = useState('');
  const [timeline, setTimeline] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    const ctrl = new AbortController();
    api.listIncidents('?limit=20', ctrl.signal).then((res) => {
      const items = res.items || [];
      setIncidents(items);
      if (incidentParam) setSelectedId(incidentParam);
      else if (items.length) setSelectedId(items[0].id);
      else setLoading(false);
    }).catch((e) => { if (e.name !== 'AbortError') { setError(String(e.message || e)); setLoading(false); } });
    return () => ctrl.abort();
    // Deep link from global search: select the incident once on mount.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (incidentParam) setSelectedId(incidentParam);
  }, [incidentParam]);

  useEffect(() => {
    if (!selectedId) return;
    const ctrl = new AbortController();
    setLoading(true);
    api.getTimeline(selectedId, ctrl.signal).then(setTimeline).catch((e) => {
      if (e.name !== 'AbortError') setError(String(e.message || e));
    }).finally(() => setLoading(false));
    return () => ctrl.abort();
  }, [selectedId]);

  const items = timeline?.items || [];
  const techniques = timeline?.attack_techniques || [];

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-content">{t('الجدول الزمني للهجوم')}</h1>
        <p className="text-muted text-sm">{t('تسلسل مراحل الهجوم المكتشفة وتقنيات MITRE ATT&CK')}</p>
      </div>

      {techniqueParam && (
        <div
          data-testid="timeline-technique-filter"
          className="card px-4 py-3 rounded-xl border border-accent/40 bg-accent/5 text-sm text-content"
        >
          {t('عرض الحادثة لتقنية MITRE:')} <span className="font-mono text-accent">{techniqueParam}</span>
        </div>
      )}

      <div className="card p-6 glass rounded-2xl shadow-card space-y-6">
        {incidents.length > 1 && (
          <select value={selectedId} onChange={(e) => setSelectedId(e.target.value)} className="py-2 px-3 bg-canvas border border-line rounded-xl text-sm text-content">
            {incidents.map((inc) => (
              <option key={inc.id} value={inc.id}>{inc.title} ({inc.severity})</option>
            ))}
          </select>
        )}

        {error ? (
          <p className="text-sm text-danger">{t('تعذّر تحميل البيانات')} — {error}</p>
        ) : loading ? (
          <p className="text-sm text-muted">{t('جارٍ التحميل...')}</p>
        ) : items.length === 0 ? (
          <p className="text-sm text-muted text-center py-8">{t('لا توجد بيانات للجدول الزمني بعد')}</p>
        ) : (
          <div className="relative border-s-2 border-line ps-6 space-y-6 ms-4">
            {items.map((item, i) => (
              <div key={i} className="relative">
                <div className={`absolute -start-[31px] top-0 w-4 h-4 rounded-full border-2 border-canvas ${item.entry_type === 'event' ? 'bg-success' : item.entry_type === 'agent_run' ? 'bg-accent-strong' : 'bg-dim'}`} />
                <div className="card p-4 glass rounded-xl border border-line">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-mono text-accent">{item.entry_type}</span>
                    <span className="text-xs text-dim font-mono">{new Date(item.timestamp).toLocaleString()}</span>
                  </div>
                  <h3 className="text-base font-bold text-content">{item.title}</h3>
                  {item.details?.rule_id && <p className="text-xs text-muted font-mono">Rule {item.details.rule_id} · {item.details.src_ip || ''}</p>}
                  {item.details?.status && <p className="text-xs text-muted">{item.details.status}</p>}
                </div>
              </div>
            ))}
          </div>
        )}

        {techniques.length > 0 && (
          <div className="border-t border-line pt-4">
            <h2 className="text-sm font-semibold text-content mb-3">{t('تقنيات MITRE ATT&CK')}: {techniques.length}</h2>
            <div className="flex flex-wrap gap-2">
              {techniques.map((tech) => {
                const isMatch = !!techniqueParam && tech.technique_id === techniqueParam;
                return (
                  <span
                    key={tech.id}
                    data-testid="timeline-technique-chip"
                    data-technique={tech.technique_id}
                    data-matched={isMatch ? 'true' : 'false'}
                    className={`px-2.5 py-1 rounded-full text-xs font-mono border ${isMatch ? 'bg-accent/25 text-content border-accent ring-2 ring-accent/50' : 'bg-accent/10 text-accent border-accent/30'}`}
                    title={tech.rationale}
                  >
                    {tech.technique_id} · {tech.tactic}
                  </span>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
