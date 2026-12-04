import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { useNavigate, useLocation } from 'react-router-dom';
import {
  LayoutDashboard,
  AlertCircle,
  ShieldAlert,
  Bot,
  GitCommitHorizontal as Timeline,
  HardHat,
  Layers,
  BarChart3,
  Settings,
  User,
  Bell,
  LogOut,
  Menu,
  ChevronLeft,
  ArrowRight,
  Activity,
  ShieldCheck,
  Server,
  Zap,
  FileText,
  Search,
} from 'lucide-react';

const NAV_ITEMS = [
  { id: 'soc-overview', label: 'SOC Overview', icon: LayoutDashboard, group: 'main' },
  { id: 'live-events', label: 'Live Events', icon: AlertCircle, group: 'main' },
  { id: 'incident-center', label: 'Incident Center', icon: ShieldAlert, group: 'main' },
  { id: 'investigation-room', label: 'AI Investigation', icon: Bot, group: 'main' },
  { id: 'attack-timeline', label: 'Attack Timeline', icon: Timeline, group: 'main' },
  { id: 'response-center', label: 'Response Center', icon: HardHat, group: 'main' },
  { id: 'automation-center', label: 'Automation Center', icon: Zap, group: 'main' },
  { id: 'agents-infrastructure', label: 'Agents & Infrastructure', icon: Server, group: 'main' },
  { id: 'reports', label: 'Reports & Analytics', icon: BarChart3, group: 'management' },
  { id: 'settings', label: 'Settings', icon: Settings, group: 'management' },
];

const GROUP_LABELS = {
  main: 'الرئيسي',
  management: 'الإدارة',
};

export default function Sidebar({ collapsed, user, setCollapsed }) {
  const { t } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsedState, setCollapsedState] = React.useState(collapsed ?? false);

  const isActive = (path) => {
    const currentPath = location.pathname;
    return currentPath === path || currentPath.startsWith(path + '/');
  };

  React.useEffect(() => {
    if (collapsed !== undefined) setCollapsedState(collapsed);
  }, [collapsed]);

  return (
    <aside
      className={`fixed inset-y-0 start-0 z-50 w-64 bg-[#0C1423] border-e border-[#1E2A3E] flex flex-col transition-all duration-300 ${
        collapsedState ? 'rtl:translate-x-full ltr:-translate-x-full md:translate-x-0' : ''
      }`}
    >
      <div className="flex items-center justify-between p-6 border-b border-[#1E2A3E]">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 bg-gradient-to-br from-[#3B82F6] to-[#A78BFA] rounded-lg flex items-center justify-center shadow-lg shadow-[#3B82F6]/20">
            <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 10V3L4 14h7v7l9-11h-7z" />
            </svg>
          </div>
          <span className="text-xl font-bold text-white tracking-tight">SentinelX-AI</span>
        </div>
        {collapsedState ? (
          <button
            onClick={() => setCollapsedState(false)}
            className="p-2 hover:bg-[#1E2A3E] rounded-lg transition-colors text-[#94A3B8]"
            aria-label={t("توسيع الشريط الجانبي")}
          >
            <ChevronLeft className="w-5 h-5" />
          </button>
        ) : (
          <button
            onClick={() => setCollapsedState(true)}
            className="p-2 hover:bg-[#1E2A3E] rounded-lg transition-colors text-[#94A3B8]"
            aria-label={t("إغلاق الشريط الجانبي")}
          >
            <Menu className="w-5 h-5" />
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-6">
        {Object.entries(GROUP_LABELS).map(([group, label]) => {
          const items = NAV_ITEMS.filter((i) => i.group === group);
          return (
            <div key={group} className="space-y-2">
              <h3 className="text-xs font-semibold text-[#64748B] uppercase tracking-wider mb-2 px-2">
                {t(label)}
              </h3>
              <div className="space-y-1">
                {items.map((item) => {
                  const Icon = item.icon;
                  const active = isActive(`/${item.id}`);
                  return (
                    <button
                      key={item.id}
                      onClick={() => navigate(`/${item.id}`)}
                      className={`flex items-center gap-3 px-4 py-3 rounded-xl text-sm font-medium transition-all duration-200 border border-transparent ${
                        active
                          ? 'bg-[#3B82F6]/10 border-[#3B82F6]/30 text-[#3B82F6] shadow-glow-blue'
                          : 'text-[#94A3B8] hover:text-white hover:bg-[#1E2A3E]/50 hover:border-[#1E2A3E]/50'
                      }`}
                    >
                      <Icon className={`w-5 h-5 ${active ? 'text-[#3B82F6]' : 'text-[#64748B]'}`} />
                      <span className={active ? 'font-semibold' : 'font-normal'}>{item.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      <div className="p-4 border-t border-[#1E2A3E]">
        <div className="flex items-center gap-3 p-3 bg-[#111C2E] rounded-xl border border-[#1E2A3E]/50">
          <div className="w-10 h-10 rounded-full bg-[#111C2E] border border-[#1E2A3E] flex items-center justify-center overflow-hidden">
            {user?.avatar ? (
              <img src={user.avatar} alt="User" className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full bg-[#3B82F6]/20 flex items-center justify-center">
                {user?.name?.charAt(0) || 'U'}
              </div>
            )}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-white truncate">{user?.name || t('المستخدم')}</p>
            <p className="text-xs text-[#64748B] truncate">{user?.email || ''}</p>
          </div>
          <div className="flex items-center gap-2">
            <span className="w-2 h-2 rounded-full bg-[#10B981] animate-pulse" />
            <span className="text-xs text-[#10B981] font-medium">{t('متصل')}</span>
          </div>
        </div>
        <div className="mt-3">
          <button
            onClick={() => navigate('/logout')}
            className="w-full flex items-center gap-3 px-4 py-2.5 text-sm font-medium text-[#94A3B8] hover:text-white hover:bg-[#1E2A3E]/50 rounded-lg transition-colors"
          >
            <LogOut className="w-4 h-4" />
            {t('تسجيل الخروج')}
          </button>
        </div>
      </div>
    </aside>
  );
}