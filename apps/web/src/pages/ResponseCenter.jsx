import React, { useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { ShieldCheck, CheckCircle2, AlertCircle, XCircle, Play } from 'lucide-react';


export default function ResponseCenter() {
  const { t } = useLanguage();
  const ACTIONS = [
    { id: 'ACT-01', title: t('عزل الخادم المصاب عن الشبكة'), incident: 'INC-1047', risk: t('عالي'), target: 'web-server', status: 'pending', aiReason: t('تم رصد حركة C2 خارجية مؤكدة من الخادم') },
    { id: 'ACT-02', title: t('حظر IP المهاجم على الجدار الناري'), incident: 'INC-1047', risk: t('منخفض'), target: '185.199.110.72', status: 'pending', aiReason: t('عنوان IP متورط في هجمات SSH Brute Force') },
    { id: 'ACT-03', title: t('إعادة تعيين كلمة مرور الحساب'), incident: 'INC-1046', risk: t('متوسط'), target: 'admin_user', status: 'approved', aiReason: t('احتمال تسريب بيانات الاعتماد') },
  ];

  const [actions, setActions] = useState(ACTIONS);

  const handleAction = (id, newStatus) => {
    setActions(actions.map(a => a.id === id ? { ...a, status: newStatus } : a));
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">{t('مركز الاستجابة')}</h1>
        <p className="text-[#94A3B8] text-sm">{t('مراجعة واعتماد الإجراءات المقترحة من قبل الذكاء الاصطناعي (Human-in-the-Loop)')}</p>
      </div>

      <div className="space-y-4">
        {actions.map((act) => (
          <div key={act.id} className="card p-5 glass rounded-2xl shadow-card flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="space-y-1">
              <div className="flex items-center gap-3">
                <span className="text-xs font-mono text-[#3B82F6]">{act.id}</span>
                <span className="text-xs text-[#64748B]">{act.incident}</span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-bold ${act.risk === t('عالي') ? 'bg-[#F43F5E]/10 text-[#F43F5E]' : 'bg-[#F59E0B]/10 text-[#F59E0B]'}`}>
                  {t('خطر:')} {act.risk}
                </span>
              </div>
              <h3 className="text-lg font-bold text-white">{act.title}</h3>
              <p className="text-sm text-[#94A3B8]">{act.aiReason}</p>
              <p className="text-xs font-mono text-[#A78BFA]">{t('الهدف:')} {act.target}</p>
            </div>

            <div className="flex items-center gap-3">
              {act.status === 'pending' ? (
                <>
                  <button
                    onClick={() => handleAction(act.id, 'approved')}
                    className="flex items-center gap-1 px-4 py-2 bg-[#10B981] text-white rounded-xl text-sm font-medium hover:bg-[#059669] transition-colors shadow-glow-green"
                  >
                    <CheckCircle2 className="w-4 h-4" /> {t('اعتماد وتنفيذ')}
                  </button>
                  <button
                    onClick={() => handleAction(act.id, 'rejected')}
                    className="flex items-center gap-1 px-4 py-2 bg-[#111C2E] border border-[#1E2A3E] text-[#F43F5E] rounded-xl text-sm font-medium hover:bg-[#F43F5E]/10 transition-colors"
                  >
                    <XCircle className="w-4 h-4" /> {t('رفض')}
                  </button>
                </>
              ) : (
                <span className={`px-3 py-1 rounded-xl text-xs font-bold ${act.status === 'approved' ? 'bg-[#10B981]/10 text-[#10B981]' : 'bg-[#F43F5E]/10 text-[#F43F5E]'}`}>
                  {act.status === 'approved' ? t('تم الاعتماد والتنفيذ') : t('مرفوض')}
                </span>
              )}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}