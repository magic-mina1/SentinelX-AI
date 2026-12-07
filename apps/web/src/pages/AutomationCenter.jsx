import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { Zap, Play, CheckCircle2, Clock, AlertTriangle, ArrowRight } from 'lucide-react';


export default function AutomationCenter() {
  const { t } = useLanguage();
  const WORKFLOWS = [
    { id: 'WF-1', name: 'Incident Triage Workflow', desc: t('استقبال التنبيهات من Wazuh وتصنيفها آلياً عبر FastAPI'), status: 'active', lastRun: t('منذ دقيقتين'), runs: 1420 },
    { id: 'WF-2', name: 'Human Approval & Response', desc: t('إرسال طلبات الموافقة للمحللين ثم تنفيذ أوامر العزل والحظر'), status: 'active', lastRun: t('منذ 15 دقيقة'), runs: 85 },
    { id: 'WF-3', name: 'Incident Lifecycle & Notifications', desc: t('تحديث حالة الحادثة وإرسال إشعارات وإنشاء تذاكر GitHub Issues'), status: 'active', lastRun: t('منذ ساعة'), runs: 310 },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">{t('مركز الأتمتة (n8n Workflows)')}</h1>
        <p className="text-[#94A3B8] text-sm">{t('مراقبة وتشغيل مسارات العمل الآلية المتكاملة مع FastAPI')}</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {WORKFLOWS.map((wf) => (
          <div key={wf.id} className="card p-6 glass rounded-2xl shadow-card flex flex-col justify-between">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <div className="w-10 h-10 rounded-xl bg-[#A78BFA]/20 text-[#A78BFA] flex items-center justify-center">
                  <Zap className="w-5 h-5" />
                </div>
                <span className="flex items-center gap-1 text-xs font-bold text-[#10B981] bg-[#10B981]/10 px-2 py-0.5 rounded-full">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#10B981]" /> {t('نشط')}
                </span>
              </div>
              <h3 className="text-lg font-bold text-white">{wf.name}</h3>
              <p className="text-xs text-[#94A3B8] leading-relaxed">{wf.desc}</p>
            </div>

            <div className="mt-6 pt-4 border-t border-[#17292F] flex items-center justify-between text-xs text-[#64748B]">
              <span>{t('آخر تشغيل:')} {wf.lastRun}</span>
              <span className="font-mono text-[#2DD4BF]">{wf.runs} {t('تشغيل')}</span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}