import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { GitCommitHorizontal as Timeline, CheckCircle2, AlertCircle, Clock, ArrowRight } from 'lucide-react';


export default function AttackTimeline() {
  const { t } = useLanguage();
  const ATTACK_STEPS = [
    { step: t('1. الوصول الأولي'), time: '14:42:00', title: t('فشل SSH متكرر'), desc: t('محاولة تسجيل دخول فاشلة من IP 185.199.110.72'), status: 'completed' },
    { step: t('2. التنفيذ'), time: '14:43:15', title: t('تشغيل سكربت مشبوه'), desc: t('تم تنفيذ أمر غير مصرح به على الخادم'), status: 'completed' },
    { step: t('3. الثبات'), time: '14:45:00', title: t('إنشاء حساب خلفي'), desc: t('إضافة حساب جديد بصلاحيات جذرية'), status: 'running' },
    { step: t('4. الاستخلاص'), time: '14:48:30', title: t('نقل بيانات حساسة'), desc: t('محاولة إرسال بيانات إلى خادم خارجي'), status: 'pending' },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">{t('الجدول الزمني للهجوم')}</h1>
        <p className="text-[#94A3B8] text-sm">{t('تسلسل مراحل الهجوم المكتشفة وتقنيات MITRE ATT&CK')}</p>
      </div>

      <div className="card p-6 glass rounded-2xl shadow-card space-y-6">
        <div className="relative border-s-2 border-[#1E2A3E] ps-6 space-y-8 ms-4">
          {ATTACK_STEPS.map((item, i) => (
            <div key={i} className="relative">
              <div className={`absolute -start-[31px] top-0 w-4 h-4 rounded-full border-2 border-[#080D18] ${item.status === 'completed' ? 'bg-[#10B981]' : item.status === 'running' ? 'bg-[#3B82F6] animate-pulse' : 'bg-[#64748B]'}`} />
              <div className="card p-5 glass rounded-xl border border-[#1E2A3E]">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-mono text-[#3B82F6]">{item.step}</span>
                  <span className="text-xs text-[#64748B] font-mono">{item.time}</span>
                </div>
                <h3 className="text-lg font-bold text-white mb-1">{item.title}</h3>
                <p className="text-sm text-[#94A3B8]">{item.desc}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}