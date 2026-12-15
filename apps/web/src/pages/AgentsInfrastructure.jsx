import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { Server, Activity, Cpu, HardDrive, CheckCircle2, AlertTriangle, Clock } from 'lucide-react';


export default function AgentsInfrastructure() {
  const { t } = useLanguage();
  const AGENTS = [
    { name: 'Log Analyst', team: 'Team 2', status: 'healthy', cpu: '12%', mem: '256MB', lastBeat: t('الآن') },
    { name: 'Correlation Agent', team: 'Team 2', status: 'healthy', cpu: '8%', mem: '180MB', lastBeat: t('الآن') },
    { name: 'Threat Hunter', team: 'Team 2', status: 'warning', cpu: '45%', mem: '512MB', lastBeat: t('منذ دقيقتين') },
    { name: 'Incident Analyst', team: 'Team 2', status: 'healthy', cpu: '5%', mem: '120MB', lastBeat: t('الآن') },
    { name: 'Response Advisor', team: 'Team 2', status: 'healthy', cpu: '3%', mem: '95MB', lastBeat: t('الآن') },
    { name: 'Wazuh Bridge Script', team: 'Team 1', status: 'healthy', cpu: '2%', mem: '45MB', lastBeat: t('الآن') },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-content">{t('الوكلاء والبنية التحتية')}</h1>
        <p className="text-muted text-sm">{t('مراقبة صحة الوكلاء الذكيين وخدمات البنية التحتية')}</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {AGENTS.map((ag, i) => (
          <div key={i} className="card p-5 glass rounded-2xl shadow-card space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="w-10 h-10 rounded-xl bg-accent/20 text-accent flex items-center justify-center">
                  <Server className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-content">{ag.name}</h3>
                  <p className="text-xs text-dim">{ag.team}</p>
                </div>
              </div>
              <span className={`px-2 py-0.5 rounded text-xs font-bold ${ag.status === 'healthy' ? 'bg-success/10 text-success' : 'bg-warning/10 text-warning'}`}>
                {ag.status === 'healthy' ? t('سليم') : t('تحذير')}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs p-3 bg-canvas rounded-xl border border-line">
              <div>
                <span className="text-dim">CPU:</span>
                <span className="text-content font-mono font-bold ms-1">{ag.cpu}</span>
              </div>
              <div>
                <span className="text-dim">RAM:</span>
                <span className="text-content font-mono font-bold ms-1">{ag.mem}</span>
              </div>
            </div>

            <div className="text-xs text-dim text-right">
              {t('نبض النظام:')} <span className="text-success">{ag.lastBeat}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}