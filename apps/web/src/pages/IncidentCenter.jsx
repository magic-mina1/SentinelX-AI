import React, { useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import {
  ShieldAlert,
  Search,
  Plus,
  UserCheck,
  CheckCircle2,
  Clock,
  ExternalLink,
  Filter,
} from 'lucide-react';


export default function IncidentCenter() {
  const { t } = useLanguage();
  const INCIDENTS = [
    { id: 'INC-1047', title: t('محاولة اختراق SSH مشبوهة'), severity: 'critical', status: t('تحقيق'), assignedTo: t('أحمد مستطا'), updated: t('منذ ساعتين'), risk: 92, assets: 'web-server, 182.168.1.10' },
    { id: 'INC-1046', title: t('نشاط برمجيات خبيثة متقدم'), severity: 'high', status: t('مفتوح'), assignedTo: t('سارة أحمد'), updated: t('منذ 5 دقائق'), risk: 78, assets: 'linux-server' },
    { id: 'INC-1045', title: t('فحص المنافذ المتكرر'), severity: 'medium', status: t('مفتوح'), assignedTo: t('عمر البسطي'), updated: t('منذ 12 دقيقة'), risk: 54, assets: 'network' },
    { id: 'INC-1044', title: t('صلاحية مزايدة مشبوهة'), severity: 'high', status: t('تحقيق'), assignedTo: t('عبدالرحمن'), updated: t('منذ 18 دقيقة'), risk: 81, assets: 'dc-server' },
    { id: 'INC-1043', title: t('DNS استعلام غير عادي'), severity: 'low', status: t('تم الحل'), assignedTo: t('محروس أسامة'), updated: t('منذ 32 دقيقة'), risk: 23, assets: 'workstation' },
  ];

  const [selectedInc, setSelectedInc] = useState(INCIDENTS[0]);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{t('مركز الحوادث')}</h1>
          <p className="text-[#94A3B8] text-sm">{t('إدارة وتتبع الحوادث الأمنية في النظام')}</p>
        </div>
        <button className="flex items-center gap-2 px-4 py-2 bg-[#3B82F6] text-white rounded-xl font-medium hover:bg-[#2563EB] transition-colors shadow-glow-blue">
          <Plus className="w-4 h-4" /> {t('حالة جديدة')}
        </button>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        {[
          { label: t('الحوادث النشطة'), val: '12', color: 'text-[#F43F5E]' },
          { label: t('الحرجة اليوم'), val: '3', color: 'text-[#FBBF24]' },
          { label: t('تم حسمها'), val: '18', color: 'text-[#10B981]' },
          { label: t('متوسط زمن الحل'), val: t('24 دقيقة'), color: 'text-[#3B82F6]' },
        ].map((item, i) => (
          <div key={i} className="card p-4 glass rounded-2xl shadow-card">
            <p className="text-xs text-[#64748B] mb-1">{item.label}</p>
            <p className={`text-2xl font-bold ${item.color}`}>{item.val}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <div className="card p-4 glass rounded-2xl flex items-center justify-between gap-4">
            <div className="relative flex-1">
              <Search className="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[#64748B]" />
              <input
                type="text"
                placeholder={t("البحث في الحوادث...")}
                className="w-full ps-10 pe-4 py-2 bg-[#080D18] border border-[#1E2A3E] rounded-xl text-sm text-white focus:outline-none focus:border-[#3B82F6]"
              />
            </div>
            <select className="px-3 py-2 bg-[#080D18] border border-[#1E2A3E] rounded-xl text-sm text-[#94A3B8]">
              <option>{t('جميع الحالات')}</option>
              <option>{t('مفتوح')}</option>
              <option>{t('تحقيق')}</option>
              <option>{t('تم الحل')}</option>
            </select>
          </div>

          <div className="card glass rounded-2xl overflow-hidden shadow-card">
            <div className="overflow-x-auto">
              <table className="w-full text-right border-collapse">
                <thead className="bg-[#0C1423]">
                  <tr className="text-[#64748B] text-xs border-b border-[#1E2A3E]">
                    <th className="p-4 font-semibold">{t('رقم الحادثة')}</th>
                    <th className="p-4 font-semibold">{t('الشدة')}</th>
                    <th className="p-4 font-semibold">{t('العنوان')}</th>
                    <th className="p-4 font-semibold">{t('الحالة')}</th>
                    <th className="p-4 font-semibold">{t('المسؤول')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1E2A3E]/50">
                  {INCIDENTS.map((inc) => (
                    <tr
                      key={inc.id}
                      onClick={() => setSelectedInc(inc)}
                      className={`hover:bg-[#1E2A3E]/30 cursor-pointer transition-colors ${selectedInc.id === inc.id ? 'bg-[#3B82F6]/10' : ''}`}
                    >
                      <td className="p-4 font-mono text-sm text-white">{inc.id}</td>
                      <td className="p-4">
                        <span className={`px-2 py-0.5 rounded text-xs font-bold ${inc.severity === 'critical' ? 'bg-[#F43F5E]/10 text-[#F43F5E]' : inc.severity === 'high' ? 'bg-[#F59E0B]/10 text-[#F59E0B]' : 'bg-[#3B82F6]/10 text-[#3B82F6]'}`}>
                          {inc.severity}
                        </span>
                      </td>
                      <td className="p-4 text-sm font-medium text-white">{inc.title}</td>
                      <td className="p-4 text-xs font-bold text-[#3B82F6]">{inc.status}</td>
                      <td className="p-4 text-sm text-[#94A3B8]">{inc.assignedTo}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div className="space-y-4">
          <div className="card p-6 glass rounded-2xl shadow-card space-y-4">
            <h3 className="text-lg font-bold text-white border-b border-[#1E2A3E] pb-3">{t('تفاصيل الحادثة')}</h3>
            <div className="flex items-center justify-between">
              <span className="text-xl font-bold text-white">{selectedInc.id}</span>
              <span className="px-3 py-1 rounded bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-[#F43F5E] text-xs font-bold">
                {selectedInc.severity}
              </span>
            </div>
            <p className="text-sm text-[#94A3B8]">{selectedInc.title}</p>
            <div className="p-4 bg-[#080D18] rounded-xl border border-[#1E2A3E] flex items-center justify-between">
              <div>
                <p className="text-xs text-[#64748B]">{t('درجة المخاطر')}</p>
                <p className="text-2xl font-bold text-[#F43F5E]">{selectedInc.risk} / 100</p>
              </div>
              <div className="text-left">
                <p className="text-xs text-[#64748B]">{t('الحالة')}</p>
                <p className="text-sm font-bold text-[#3B82F6]">{selectedInc.status}</p>
              </div>
            </div>
            <div>
              <p className="text-xs text-[#64748B] mb-1">{t('الأصول المتأثرة')}</p>
              <p className="text-sm font-mono text-white">{selectedInc.assets}</p>
            </div>
            <button className="w-full py-3 bg-[#3B82F6] text-white rounded-xl font-medium hover:bg-[#2563EB] transition-colors shadow-glow-blue flex items-center justify-center gap-2">
              <ShieldAlert className="w-4 h-4" /> {t('فتح غرفة التحقيق الذكية')}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}