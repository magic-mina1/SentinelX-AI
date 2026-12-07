import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { BarChart3, Download, Calendar, Filter } from 'lucide-react';

export default function ReportsAnalytics() {
  const { t } = useLanguage();
  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{t('التقارير والتحليلات')}</h1>
          <p className="text-[#94A3B8] text-sm">{t('تقارير اتجاهات التهديدات وأداء الاستجابة القابلة للتصدير')}</p>
        </div>
        <button className="flex items-center gap-2 px-4 py-2 bg-[#0D9488] text-white rounded-xl text-sm font-medium hover:bg-[#0F766E] transition-colors shadow-glow-blue">
          <Download className="w-4 h-4" /> {t('تصدير التقرير الشهري')}
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="card p-6 glass rounded-2xl shadow-card space-y-4">
          <h3 className="text-lg font-bold text-white">{t('اتجاه الحوادث الأمنية')}</h3>
          <div className="h-48 bg-[#050B0F] rounded-xl border border-[#17292F] flex items-center justify-center text-[#64748B] text-sm">
            {t('رسم بياني لاتجاه الحوادث عبر الزمن')}
          </div>
        </div>

        <div className="card p-6 glass rounded-2xl shadow-card space-y-4">
          <h3 className="text-lg font-bold text-white">{t('توزيع مصادر التهديد')}</h3>
          <div className="h-48 bg-[#050B0F] rounded-xl border border-[#17292F] flex items-center justify-center text-[#64748B] text-sm">
            {t('توزيع الجغرافيا ومصادر IP')}
          </div>
        </div>
      </div>
    </div>
  );
}