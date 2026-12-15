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
  Bell,
  LogOut,
  ChevronLeft,
  PanelLeftClose,
  PanelLeftOpen,
  Server,
  Zap,
  BrainCircuit,
  X,
} from 'lucide-react';
import BrandEmblem from './BrandEmblem';

const NAV_ITEMS = [
  { id: 'soc-overview', labelAr: 'نظرة عامة على SOC', labelEn: 'SOC Overview', icon: LayoutDashboard, group: 'main' },
  { id: 'live-events', labelAr: 'الأحداث المباشرة', labelEn: 'Live Events', icon: AlertCircle, group: 'main' },
  { id: 'incident-center', labelAr: 'مركز الحوادث', labelEn: 'Incident Center', icon: ShieldAlert, group: 'main' },
  { id: 'investigation-room', labelAr: 'التحقيق بالذكاء الاصطناعي', labelEn: 'AI Investigation', icon: Bot, group: 'main' },
  { id: 'mas', labelAr: 'تحليل Anthropic MAS', labelEn: 'Anthropic MAS', icon: BrainCircuit, group: 'main' },
  { id: 'attack-timeline', labelAr: 'الخط الزمني للهجوم', labelEn: 'Attack Timeline', icon: Timeline, group: 'main' },
  { id: 'response-center', labelAr: 'مركز الاستجابة', labelEn: 'Response Center', icon: HardHat, group: 'main' },
  { id: 'automation-center', labelAr: 'مركز الأتمتة', labelEn: 'Automation Center', icon: Zap, group: 'main' },
  { id: 'agents-infrastructure', labelAr: 'الوكلاء والبنية التحتية', labelEn: 'Agents & Infrastructure', icon: Server, group: 'main' },
  { id: 'reports', labelAr: 'التقارير والتحليلات', labelEn: 'Reports & Analytics', icon: BarChart3, group: 'management' },
  { id: 'notifications', labelAr: 'الإشعارات', labelEn: 'Notifications', icon: Bell, group: 'management' },
  { id: 'settings', labelAr: 'الإعدادات', labelEn: 'Settings', icon: Settings, group: 'management' },
];

const GROUP_LABELS = {
  main: { ar: 'القائمة الرئيسية', en: 'Main' },
  management: { ar: 'الإدارة', en: 'Management' },
};

export default function Sidebar({
  collapsed,
  user,
  setCollapsed,
  mobileOpen = false,
  setMobileOpen,
}) {
  const { t, lang } = useLanguage();
  const navigate = useNavigate();
  const location = useLocation();
  const collapsedState = collapsed ?? false;
  const setCollapsedState = (v) => setCollapsed && setCollapsed(v);
  const L = (ar, en) => (lang === 'en' ? en : ar);

  const isActive = (path) => {
    const currentPath = location.pathname;
    return currentPath === path || currentPath.startsWith(path + '/');
  };

  return (
    <aside
      id="app-sidebar"
      aria-label={L('الشريط الجانبي', 'Sidebar')}
      className={`app-sidebar fixed inset-y-0 start-0 z-50 flex w-64 flex-col border-e border-line bg-surface-alt ${
        collapsedState ? 'is-collapsed' : ''
      } ${mobileOpen ? 'is-mobile-open' : ''}`}
    >
      <div className="flex items-center justify-between p-4 lg:p-5 border-b border-line">
        <button
          type="button"
          onClick={() => {
            navigate('/soc-overview');
            setMobileOpen?.(false);
          }}
          className="flex items-center gap-3 rounded-xl text-start focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          aria-label="SentinelX-AI"
        >
          <BrandEmblem className="w-9 h-9 shrink-0" />
          <span className="text-lg font-bold text-content tracking-tight whitespace-nowrap">SentinelX-AI</span>
        </button>
        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={() => setMobileOpen?.(false)}
            className="rounded-lg p-2 text-muted transition-colors hover:bg-line hover:text-content md:hidden"
            aria-label={L('إغلاق الشريط الجانبي', 'Close sidebar')}
            title={L('إغلاق الشريط الجانبي', 'Close sidebar')}
          >
            <X className="w-5 h-5" />
          </button>
          <button
            type="button"
            data-testid="sidebar-toggle"
            onClick={() => setCollapsedState(!collapsedState)}
            className="hidden rounded-lg p-2 text-muted transition-colors hover:bg-line hover:text-content md:inline-flex"
            aria-label={collapsedState ? L('توسيع الشريط الجانبي', 'Expand sidebar') : L('طي الشريط الجانبي', 'Collapse sidebar')}
            title={collapsedState ? L('توسيع الشريط الجانبي', 'Expand sidebar') : L('طي الشريط الجانبي', 'Collapse sidebar')}
            aria-controls="app-sidebar"
            aria-expanded={!collapsedState}
          >
            {collapsedState ? <PanelLeftOpen className="w-5 h-5" /> : <PanelLeftClose className="w-5 h-5" />}
          </button>
        </div>
      </div>

      <div className="flex-1 overflow-y-auto p-3 space-y-5">
        {Object.entries(GROUP_LABELS).map(([group, label]) => {
          const items = NAV_ITEMS.filter((i) => i.group === group);
          return (
            <div key={group} className="space-y-1.5">
              <h3 className="text-xs font-semibold text-dim uppercase tracking-wider mb-2 px-2">
                {L(label.ar, label.en)}
              </h3>
              <div className="space-y-1">
                {items.map((item) => {
                  const Icon = item.icon;
                  const active = isActive(`/${item.id}`);
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => {
                        navigate(`/${item.id}`);
                        setMobileOpen?.(false);
                      }}
                      aria-current={active ? 'page' : undefined}
                      className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition-all duration-200 border border-transparent ${
                        active
                          ? 'bg-accent/10 border-accent/30 text-accent shadow-glow-blue'
                          : 'text-muted hover:text-content hover:bg-line/50 hover:border-line/50'
                      }`}
                    >
                      <Icon className={`w-5 h-5 shrink-0 ${active ? 'text-accent' : 'text-dim'}`} aria-hidden="true" />
                      <span className={active ? 'font-semibold' : 'font-normal'}>
                        {L(item.labelAr, item.labelEn)}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          );
        })}
      </div>

      <div className="p-4 border-t border-line">
        <div className="flex items-center gap-3 p-3 bg-surface rounded-xl border border-line/50">
          <div className="w-10 h-10 rounded-full bg-surface border border-line flex items-center justify-center overflow-hidden shrink-0">
            {user?.avatar ? (
              <img src={user.avatar} alt={L('صورة المستخدم', 'User avatar')} className="w-full h-full object-cover" />
            ) : (
              <div className="w-full h-full bg-accent/20 flex items-center justify-center text-accent" aria-hidden="true">
                {user?.name?.charAt(0) || user?.full_name?.charAt(0) || 'S'}
              </div>
            )}
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-sm font-medium text-content truncate">
              {user?.name || user?.full_name || L('المستخدم', 'User')}
            </p>
            <p className="text-xs text-dim truncate">{user?.email || ''}</p>
            <p className="text-xs text-dim truncate">{user?.role || ''}</p>
          </div>
          <span className="w-2 h-2 rounded-full bg-success shrink-0" aria-hidden="true" />
        </div>
        <div className="mt-3">
          <button
            type="button"
            onClick={() => navigate('/logout')}
            className="w-full flex items-center gap-3 px-4 py-2.5 text-sm font-medium text-muted hover:text-content hover:bg-line/50 rounded-lg transition-colors"
          >
            <LogOut className="w-4 h-4" aria-hidden="true" />
            {L('تسجيل الخروج', 'Sign out')}
          </button>
        </div>
      </div>
    </aside>
  );
}
