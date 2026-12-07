import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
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
} from 'lucide-react';

export default function Header({ user, onMenuClick }) {
  const { t, locale } = useLanguage();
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
      color: 'text-red-400',
      bg: 'bg-red-500/10',
    },
    {
      id: '2',
      title: t('إكتمال التحقيق'),
      description: t('انتهت حالة INC-1047 بنجاح'),
      severity: 'success',
      time: t('منذ 15 دقيقة'),
      icon: 'CheckCircle',
      color: 'text-green-400',
      bg: 'bg-green-500/10',
    },
    {
      id: '3',
      title: t('تحديث النظام'),
      description: t('توفر تحديث للوكلاء الأمنيين'),
      severity: 'info',
      time: t('ساعة واحدة'),
      icon: 'Info',
      color: 'text-blue-400',
      bg: 'bg-blue-500/10',
    },
  ];

  return (
    <header className="sticky top-0 z-40 bg-[#050B0F]/90 backdrop-blur-md border-b border-[#17292F]">
      <div className="flex items-center justify-between px-6 py-4">
        <div className="flex items-center gap-4">
          <button
            onClick={onMenuClick}
            className="p-2 rounded-lg hover:bg-[#17292F] transition-colors text-[#94A3B8] hover:text-white md:hidden"
            aria-label={t("قائمة التنقل")}
          >
            <Menu className="w-5 h-5" />
          </button>
          <h1 className="text-xl font-bold text-white tracking-tight hidden md:block whitespace-nowrap">SentinelX-AI</h1>
          <div className="hidden md:flex items-center gap-6 px-4 py-2 bg-[#08131A] rounded-xl border border-[#17292F]">
            <div className="relative w-64">
              <Search className="absolute end-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[#64748B]" />
              <input
                type="text"
                placeholder={t("البحث في الأحداث والحوادث...")}
                className="w-full pe-10 ps-4 py-2 bg-[#050B0F] border border-[#17292F] rounded-lg text-sm text-white focus:outline-none focus:border-[#2DD4BF] focus:ring-1 focus:ring-[#2DD4BF] transition-all"
              />
            </div>
            <div className="hidden 2xl:flex items-center gap-3 text-sm whitespace-nowrap">
              <div className="flex items-center gap-2 px-3 py-1.5 bg-[#0B171D] rounded-lg border border-[#17292F]">
                <ShieldCheck className="w-4 h-4 text-[#10B981]" />
                <span className="text-[#10B981] font-medium">{t('النظام آمن')}</span>
              </div>
              <div className="flex items-center gap-2 px-3 py-1.5 bg-[#0B171D] rounded-lg border border-[#17292F]">
                <Activity className="w-4 h-4 text-[#2DD4BF]" />
                <span className="text-[#2DD4BF] font-medium">{t('142 حدث/ثانية')}</span>
              </div>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-4">
          <LanguageToggle />
          <div className="hidden lg:flex flex-col items-end gap-1 whitespace-nowrap">
            <p className="text-xs text-[#64748B]">{t('آخر تحديث')}</p>
            <p className="text-xs font-mono text-[#2DD4BF]">{new Date().toLocaleTimeString(locale)}</p>
          </div>

          <div className="relative">
            <button
              onClick={() => setNotificationsOpen(!notificationsOpen)}
              className="relative p-2 rounded-lg hover:bg-[#17292F] transition-colors text-[#94A3B8] hover:text-white"
              aria-label={t("الإشعارات")}
            >
              <Bell className="w-5 h-5" />
              <span className="absolute top-1 end-1 w-2 h-2 bg-[#F43F5E] rounded-full border-2 border-[#050B0F]" />
            </button>
            {notificationsOpen && (
              <div className="absolute end-0 mt-2 w-80 bg-[#0B171D] border border-[#17292F] rounded-xl shadow-2xl z-50 animate-fade-in">
                <div className="p-3 border-b border-[#17292F]">
                  <h3 className="text-sm font-bold text-white">{t('الإشعارات')}</h3>
                </div>
                <div className="max-h-60 overflow-y-auto py-2 space-y-2">
                  {notifications.map((n) => (
                    <div key={n.id} className="flex items-start gap-3 p-3 rounded-lg bg-[#050B0F]/50 hover:bg-[#17292F]/50 cursor-pointer transition-colors">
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
                        <p className="text-sm font-medium text-white truncate">{n.title}</p>
                        <p className="text-xs text-[#64748B] truncate">{n.description}</p>
                        <p className="text-[10px] text-[#64748B] mt-1">{n.time}</p>
                      </div>
                    </div>
                  ))}
                </div>
                <div className="p-3 border-t border-[#17292F]">
                  <button
                    onClick={() => setNotificationsOpen(false)}
                    className="w-full py-2 text-sm font-medium text-[#2DD4BF] hover:text-[#2DD4BF]/80 transition-colors"
                  >
                    {t('عرض كل الإشعارات')}
                  </button>
                </div>
              </div>
            )}
          </div>

          <div className="flex items-center gap-3 px-4 py-2 bg-[#0B171D] rounded-xl border border-[#17292F]">
            <div className="w-8 h-8 rounded-full bg-[#2DD4BF]/20 flex items-center justify-center overflow-hidden border border-[#2DD4BF]/30">
              {user?.name?.charAt(0) || 'U'}
            </div>
            <div className="hidden md:block text-right">
              <p className="text-sm font-medium text-white">{user?.name || t('المستخدم')}</p>
              <p className="text-xs text-[#64748B]">{user?.role || t('محلل أمن')}</p>
            </div>
          </div>
        </div>
      </div>
    </header>
  );
}