import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { useTheme } from '@/context/ThemeContext';
import LanguageToggle from './LanguageToggle';
import { useNavigate } from 'react-router-dom';
import {
  Bell,
  Search,
  User,
  ShieldCheck,
  Activity,
  Menu,
  ChevronRight,
  Clock,
  Globe,
  Moon,
  Sun,
} from 'lucide-react';

export default function Header({
  user,
  onMenuClick,
  onToggleSidebar,
  sidebarCollapsed = false,
  mobileNavOpen = false,
}) {
  const { t, locale } = useLanguage();
  const { theme, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const [notificationsOpen, setNotificationsOpen] = React.useState(false);
  const [searchOpen, setSearchOpen] = React.useState(false);

  const notifications = [
    {
      id: '1',
      title: t('تنبيه أمني جديد'),
      description: t('محاولة SSH مشبوهة من IP 185.199.110.72'),
      severity: 'critical',
      time: t('منذ دقيقتين'),
      icon: 'AlertTriangle',
      color: 'text-danger',
      bg: 'bg-danger/10',
    },
    {
      id: '2',
      title: t('إكتمال التحقيق'),
      description: t('انتهت حالة INC-1047 بنجاح'),
      severity: 'success',
      time: t('منذ 15 دقيقة'),
      icon: 'CheckCircle',
      color: 'text-success',
      bg: 'bg-success/10',
    },
    {
      id: '3',
      title: t('تحديث النظام'),
      description: t('توفر تحديث للوكلاء الأمنيين'),
      severity: 'info',
      time: t('ساعة واحدة'),
      icon: 'Info',
      color: 'text-info',
      bg: 'bg-info/10',
    },
  ];

  return (
    <header className="sticky top-0 z-40 bg-canvas/90 backdrop-blur-md border-b border-line">
      <div className="flex items-center justify-between px-6 py-4">
        <div className="flex items-center gap-4">
          <button
            onClick={onMenuClick}
            className="p-2 rounded-lg hover:bg-line transition-colors text-muted hover:text-content md:hidden"
            aria-label={t('قائمة التنقل')}
            aria-controls="app-sidebar"
            aria-expanded={mobileNavOpen}
          >
            <Menu className="w-5 h-5" />
          </button>
          {sidebarCollapsed && (
            <button
              onClick={onToggleSidebar}
              className="hidden rounded-lg p-2 text-muted transition-colors hover:bg-line hover:text-content md:inline-flex"
              aria-label={t('توسيع الشريط الجانبي')}
              aria-controls="app-sidebar"
              aria-expanded={false}
            >
              <Menu className="w-5 h-5" />
            </button>
          )}
          <h1 className="text-xl font-bold text-content tracking-tight hidden md:block whitespace-nowrap">SentinelX-AI</h1>
          <div className="hidden md:flex items-center gap-6 px-4 py-2 bg-surface-alt rounded-xl border border-line">
            <div className="relative w-64">
              <Search className="absolute end-3 top-1/2 -translate-y-1/2 w-4 h-4 text-dim" />
              <input
                type="text"
                placeholder={t("البحث في الأحداث والحوادث...")}
                className="w-full pe-10 ps-4 py-2 bg-canvas border border-line rounded-lg text-sm text-content focus:outline-none focus:border-accent focus:ring-1 focus:ring-accent transition-all"
              />
            </div>
            <div className="hidden 2xl:flex items-center gap-3 text-sm whitespace-nowrap">
              <div className="flex items-center gap-2 px-3 py-1.5 bg-surface rounded-lg border border-line">
                <ShieldCheck className="w-4 h-4 text-success" />
                <span className="text-success font-medium">{t('النظام آمن')}</span>
              </div>
              <div className="flex items-center gap-2 px-3 py-1.5 bg-surface rounded-lg border border-line">
                <Activity className="w-4 h-4 text-accent" />
                <span className="text-accent font-medium">{t('142 حدث/ثانية')}</span>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <LanguageToggle />
          <button
            type="button"
            onClick={toggleTheme}
            className="p-2 rounded-lg text-muted hover:text-content hover:bg-line transition-colors"
            aria-label={theme === 'dark' ? t('التبديل إلى الوضع الفاتح') : t('التبديل إلى الوضع الداكن')}
            title={theme === 'dark' ? t('الوضع الفاتح') : t('الوضع الداكن')}
            aria-pressed={theme === 'light'}
          >
            {theme === 'dark' ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
          </button>
          <div className="hidden lg:flex flex-col items-end gap-1 whitespace-nowrap">
            <p className="text-xs text-dim">{t('آخر تحديث')}</p>
            <p className="text-xs font-mono text-accent">{new Date().toLocaleTimeString(locale)}</p>
          </div>

          <div className="relative">
            <button
              onClick={() => setNotificationsOpen(!notificationsOpen)}
              className="relative p-2 rounded-lg hover:bg-line transition-colors text-muted hover:text-content"
              aria-label={t("الإشعارات")}
            >
              <Bell className="w-5 h-5" />
              <span className="absolute top-1 end-1 w-2 h-2 bg-danger rounded-full border-2 border-canvas" />
            </button>
            {notificationsOpen && (
              <div className="absolute end-0 mt-2 w-80 bg-surface border border-line rounded-xl shadow-2xl z-50 animate-fade-in">
                <div className="p-3 border-b border-line">
                  <h3 className="text-sm font-bold text-content">{t('الإشعارات')}</h3>
                </div>
                <div className="max-h-60 overflow-y-auto py-2 space-y-2">
                  {notifications.map((n) => (
                    <div key={n.id} className="flex items-start gap-3 p-3 rounded-lg bg-canvas/50 hover:bg-line/50 cursor-pointer transition-colors">
                      <div className={`w-8 h-8 rounded flex items-center justify-center flex-shrink-0 ${n.bg} ${n.color}`}>
                        {n.icon === 'AlertTriangle' && (
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                          </svg>
                        )}
                        {n.icon === 'CheckCircle' && (
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                          </svg>
                        )}
                        {n.icon === 'Info' && (
                          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                          </svg>
                        )}
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-content truncate">{n.title}</p>
                        <p className="text-xs text-dim truncate">{n.description}</p>
                        <p className="text-[10px] text-dim mt-1">{n.time}</p>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="p-3 border-t border-line">
                  <button
                    onClick={() => setNotificationsOpen(false)}
                    className="w-full py-2 text-sm font-medium text-accent hover:text-accent/80 transition-colors"
                  >
                    {t('عرض كل الإشعارات')}
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center gap-3 px-4 py-2 bg-surface rounded-xl border border-line">
            <div className="w-8 h-8 rounded-full bg-accent/20 flex items-center justify-center overflow-hidden border border-accent/30">
              {user?.name?.charAt(0) || 'U'}
            </div>
            <div className="hidden md:block text-right">
              <p className="text-sm font-medium text-content">{user?.name || t('المستخدم')}</p>
              <p className="text-xs text-dim">{user?.role || t('محلل أمن')}</p>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}