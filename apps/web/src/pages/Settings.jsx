import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { useTheme } from '@/context/ThemeContext';
import { Settings as SettingsIcon, User, ShieldCheck, Bell, FileText, Monitor, Moon, Sun } from 'lucide-react';

export default function Settings() {
  const { t } = useLanguage();
  const { theme, setTheme } = useTheme();
  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-content">{t('الإعدادات')}</h1>
        <p className="text-muted text-sm">{t('إدارة الحساب، الصلاحيات، وتفضيلات النظام')}</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        <aside className="lg:col-span-1 space-y-2">
          {[
            { id: 'profile', label: t('ملف التعريف'), icon: User },
            { id: 'permissions', label: t('الصلاحيات (RBAC)'), icon: ShieldCheck },
            { id: 'notifications', label: t('الإشعارات'), icon: Bell },
            { id: 'security', label: t('الأمان'), icon: FileText },
          ].map((item) => (
            <div key={item.id} className="p-3 rounded-xl bg-surface border border-line hover:border-accent/50 transition-colors cursor-pointer flex items-center gap-3 text-sm">
              <item.icon className="w-4 h-4 text-dim" />
              <span className="text-muted">{item.label}</span>
            </div>
          ))}
        </aside>

        <div className="lg:col-span-3 card p-6 glass rounded-2xl shadow-card space-y-6">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-xl font-bold text-content">{t('ملف التعريف')}</h2>
              <p className="text-dim text-sm">{t('إدارة معلومات الحساب وتفضيلات المستخدم')}</p>
            </div>
            <button className="flex items-center gap-2 px-3 py-1.5 text-xs text-accent bg-accent/10 rounded-lg hover:bg-accent/20 transition-colors">
              <FileText className="w-3 h-3" /> {t('تصدير بيانات الحساب')}
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="space-y-3">
              <label className="text-sm font-medium text-content">{t('الاسم الكامل')}</label>
              <input className="w-full py-2 px-4 bg-canvas border border-line rounded-xl text-content focus:outline-none focus:border-accent" placeholder={t("أحمد مستطا")} />
            </div>
            <div className="space-y-3">
              <label className="text-sm font-medium text-content">{t('البريد الإلكتروني')}</label>
              <input className="w-full py-2 px-4 bg-canvas border border-line rounded-xl text-content focus:outline-none focus:border-accent" type="email" placeholder="ahmed@sentinelx.ai" />
            </div>
          </div>

          <div className="border-t border-line pt-6 space-y-4">
            <div className="flex items-center justify-between p-4 bg-canvas rounded-xl border border-line">
              <div className="flex items-center gap-3">
                <Bell className="w-5 h-5 text-accent" />
                <div>
                  <p className="text-sm font-medium text-content">{t('الإشعارات الفورية')}</p>
                  <p className="text-xs text-dim">{t('تلقي تنبيهات الحوادث الحرجة فوراً')}</p>
                </div>
                <input type="checkbox" className="custom-checkbox checked:bg-accent-strong checked:border-accent" defaultChecked />
              </div>
            </div>

            <div className="p-4 bg-canvas rounded-xl border border-line">
              <div className="flex items-center gap-3 mb-3">
                <Monitor className="w-5 h-5 text-accent" />
                <div>
                  <p className="text-sm font-medium text-content">{t('مظهر التطبيق')}</p>
                  <p className="text-xs text-dim">{t('اختر الوضع الداكن أو الفاتح، ويُحفظ اختيارك تلقائياً')}</p>
                </div>
              </div>
              <div role="group" aria-label={t('مظهر التطبيق')} className="grid grid-cols-2 gap-3">
                <button
                  type="button"
                  onClick={() => setTheme('dark')}
                  aria-pressed={theme === 'dark'}
                  className={`flex items-center justify-center gap-2 px-4 py-3 rounded-xl border text-sm font-medium transition-colors ${
                    theme === 'dark'
                      ? 'border-accent bg-accent/10 text-accent'
                      : 'border-line text-muted hover:text-content hover:border-line-strong'
                  }`}
                >
                  <Moon className="w-4 h-4" />
                  {t('الوضع الداكن')}
                </button>
                <button
                  type="button"
                  onClick={() => setTheme('light')}
                  aria-pressed={theme === 'light'}
                  className={`flex items-center justify-center gap-2 px-4 py-3 rounded-xl border text-sm font-medium transition-colors ${
                    theme === 'light'
                      ? 'border-accent bg-accent/10 text-accent'
                      : 'border-line text-muted hover:text-content hover:border-line-strong'
                  }`}
                >
                  <Sun className="w-4 h-4" />
                  {t('الوضع الفاتح')}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}