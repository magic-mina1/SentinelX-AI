import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { Settings as SettingsIcon, User, ShieldCheck, Bell, FileText, Monitor } from 'lucide-react';

export default function Settings() {
  const { t } = useLanguage();
  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">{t('الإعدادات')}</h1>
        <p className="text-[#94A3B8] text-sm">{t('إدارة الحساب، الصلاحيات، وتفضيلات النظام')}</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <aside className="lg:col-span-1 space-y-2">
          {[
            { id: 'profile', label: t('ملف التعريف'), icon: User },
            { id: 'permissions', label: t('الصلاحيات (RBAC)'), icon: ShieldCheck },
            { id: 'notifications', label: t('الإشعارات'), icon: Bell },
            { id: 'security', label: t('الأمان'), icon: FileText },
          ].map((item) => (
            <div key={item.id} className="p-3 rounded-xl bg-[#0B171D] border border-[#17292F] hover:border-[#2DD4BF]/50 transition-colors cursor-pointer flex items-center gap-3 text-sm">
              <item.icon className="w-4 h-4 text-[#64748B]" />
              <span className="text-[#94A3B8]">{item.label}</span>
            </div>
          ))}
        </aside>

        <div className="lg:col-span-3 card p-6 glass rounded-2xl shadow-card space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xl font-bold text-white">{t('ملف التعريف')}</h2>
              <p className="text-[#64748B] text-sm">{t('إدارة معلومات الحساب وتفضيلات المستخدم')}</p>
            </div>
            <button className="flex items-center gap-2 px-3 py-1.5 text-xs text-[#2DD4BF] bg-[#2DD4BF]/10 rounded-lg hover:bg-[#2DD4BF]/20 transition-colors">
              <FileText className="w-3 h-3" /> {t('تصدير بيانات الحساب')}
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-3">
              <label className="text-sm font-medium text-white">{t('الاسم الكامل')}</label>
              <input className="w-full py-2 px-4 bg-[#050B0F] border border-[#17292F] rounded-xl text-white focus:outline-none focus:border-[#2DD4BF]" placeholder={t("أحمد مستطا")} />
            </div>
            <div className="space-y-3">
              <label className="text-sm font-medium text-white">{t('البريد الإلكتروني')}</label>
              <input className="w-full py-2 px-4 bg-[#050B0F] border border-[#17292F] rounded-xl text-white focus:outline-none focus:border-[#2DD4BF]" type="email" placeholder="ahmed@sentinelx.ai" />
            </div>
          </div>

          <div className="border-t border-[#17292F] pt-6 space-y-4">
            <div className="flex items-center justify-between p-4 bg-[#050B0F] rounded-xl border border-[#17292F]">
              <div className="flex items-center gap-3">
                <Bell className="w-5 h-5 text-[#2DD4BF]" />
                <div>
                  <p className="text-sm font-medium text-white">{t('الإشعارات الفورية')}</p>
                  <p className="text-xs text-[#64748B]">{t('تلقي تنبيهات الحوادث الحرجة فوراً')}</p>
                </div>
                <input type="checkbox" className="custom-checkbox checked:bg-[#0D9488] checked:border-[#2DD4BF]" defaultChecked />
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}