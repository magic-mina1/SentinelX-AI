import React from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import {
  AlertCircle,
  ShieldAlert,
  Activity,
  Users,
  Clock,
  AlertTriangle,
  CheckCircle,
  Server,
  TrendingUp,
  TrendingDown,
  Globe,
  Play,
  Eye,
  MoreHorizontal,
} from 'lucide-react';

const SEVERITY_COLORS = {
  critical: 'bg-[#F43F5E]/10 border-[#F43F5E]/30 text-[#F43F5E]',
  high: 'bg-[#F59E0B]/10 border-[#F59E0B]/30 text-[#F59E0B]',
  medium: 'bg-[#FBBF24]/10 border-[#FBBF24]/30 text-[#FBBF24]',
  low: 'bg-[#3B82F6]/10 border-[#3B82F6]/30 text-[#3B82F6]',
};

const STATUS_COLORS = {
  online: 'bg-[#10B981]/10 border-[#10B981]/30 text-[#10B981]',
  warning: 'bg-[#F59E0B]/10 border-[#F59E0B]/30 text-[#F59E0B]',
  offline: 'bg-[#64748B]/10 border-[#64748B]/30 text-[#64748B]',
};

export default function SOCOverview() {
  const { t } = useLanguage();
  const kpis = [
    { label: t('إجمالي الأحداث الأمنية'), value: '248.7K', change: '+12.5%', trend: 'up', icon: Activity, color: 'text-[#3B82F6]' },
    { label: t('الحوادث النشطة'), value: '12', change: '+1', trend: 'up', icon: AlertCircle, color: 'text-[#F43F5E]' },
    { label: t('تنبيهات حرجة'), value: '3', change: '+0', trend: 'neutral', icon: ShieldAlert, color: 'text-[#FBBF24]' },
    { label: t('الوكلاء المتصلون'), value: '5 / 5', change: 'Healthy', trend: 'neutral', icon: Users, color: 'text-[#10B981]' },
  ];

  const incidents = [
    { id: 'INC-1047', title: t('محاولة SSH مشبوهة'), severity: 'Critical', status: t('تحقيق'), assignedTo: t('أحمد مستطا'), time: t('منذ ساعتين') },
    { id: 'INC-1046', title: t('نشاط برمجيات خبيثة'), severity: t('عالي'), status: t('مفتوح'), assignedTo: t('سارة أحمد'), time: t('منذ 5 ساعات') },
    { id: 'INC-1045', title: t('فحص ports'), severity: t('متوسط'), status: t('مفتوح'), assignedTo: t('عمرو البسطي'), time: t('منذ 12 ساعة') },
    { id: 'INC-1044', title: t('صلاحية مزايدة'), severity: t('عالي'), status: t('تحقيق'), assignedTo: t('أبراهيم عثمان'), time: t('منذ 18 ساعة') },
    { id: 'INC-1043', title: t('DNS مشبوه'), severity: t('منخفض'), status: t('تم الحل'), assignedTo: t('محمود أسامة'), time: t('منذ 32 ساعة') },
  ];

  const agents = [
    { name: 'Log Analyst', status: 'online', cpu: '12%', memory: '24%', heartbeat: t('الحالي') },
    { name: 'Correlation Agent', status: 'online', cpu: '8%', memory: '18%', heartbeat: t('الحالي') },
    { name: 'Threat Hunter', status: 'warning', cpu: '23%', memory: '31%', heartbeat: t('منذ دقيقة') },
    { name: 'Incident Analyst', status: 'online', cpu: '5%', memory: '9%', heartbeat: t('الحالي') },
    { name: 'Response Advisor', status: 'offline', cpu: '0%', memory: '0%', heartbeat: t('غير متصل') },
  ];

  const systemHealth = [
    { label: t('واجهة برمجية'), value: '98%', status: 'online' },
    { label: t('قاعدة البيانات'), value: '97%', status: 'online' },
    { label: t('الوكلاء الذكية'), value: '95%', status: 'warning' },
    { label: t('الأتمتة'), value: '96%', status: 'online' },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{t('نظرة عامة على SOC')}</h1>
          <p className="text-[#94A3B8] text-sm">{t('حالة الأمان الفعلية والمناظر التهديدية في الوقت الحقيقي')}</p>
        </div>
        <div className="flex items-center gap-3">
          <button className="flex items-center gap-2 px-4 py-2 bg-[#111C2E] border border-[#1E2A3E] rounded-xl text-[#94A3B8] hover:text-white hover:border-[#3B82F6] transition-colors text-sm">
            <Play className="w-4 h-4" /> {t('تحديث البيانات')}
          </button>
          <button className="flex items-center gap-2 px-4 py-2 bg-[#0C1423] border border-[#1E2A3E] rounded-xl text-[#94A3B8] hover:text-white hover:border-[#3B82F6] transition-colors text-sm">
            <Eye className="w-4 h-4" /> {t('عرض الكل')}
          </button>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {kpis.map((kpi, i) => {
          const TrendIcon = kpi.trend === 'up' ? TrendingUp : kpi.trend === 'down' ? TrendingDown : Clock;
          return (
            <div key={i} className="card p-5 glass rounded-2xl shadow-card relative overflow-hidden group">
              <div className="absolute top-0 end-0 w-full h-[4px] bg-gradient-to-r from-[#3B82F6] to-[#A78BFA]" />
              <div className="flex items-start justify-between mb-4">
                <div className="w-10 h-10 rounded-xl bg-[#111C2E] border border-[#1E2A3E] flex items-center justify-center text-[#3B82F6]">
                  <kpi.icon className="w-5 h-5" />
                </div>
                <MoreHorizontal className="w-4 h-4 text-[#64748B] opacity-0 group-hover:opacity-100 transition-opacity" />
              </div>
              <p className="text-[#64748B] text-sm font-medium mb-1">{kpi.label}</p>
              <div className="flex items-baseline gap-2">
                <span className="text-2xl font-bold text-white">{kpi.value}</span>
                <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                  kpi.trend === 'up' ? 'bg-[#10B981]/10 text-[#10B981]' : kpi.trend === 'down' ? 'bg-[#F43F5E]/10 text-[#F43F5E]' : 'bg-[#64748B]/10 text-[#64748B]'
                }`}>
                  {kpi.change}
                </span>
              </div>
              <div className="mt-4 h-1 w-full bg-[#1E2A3E] rounded-full overflow-hidden">
                <div className={`h-full ${kpi.color} rounded-full`} style={{ width: '65%' }} />
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left Column: Activity + Recent Incidents */}
        <div className="lg:col-span-2 space-y-6">
          <div className="card p-6 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-6">
              <div className="flex items-center gap-2">
                <Activity className="w-5 h-5 text-[#3B82F6]" />
                <h3 className="text-lg font-bold text-white">{t('نشاط الأحداث الأمنية')}</h3>
              </div>
              <button className="text-xs text-[#3B82F6] hover:text-[#60A5FA] transition-colors">{t('عرض الكل')}</button>
            </div>
            <div className="h-80 bg-[#080D18] rounded-xl border border-[#1E2A3E] p-4 relative overflow-hidden">
              {/* Mock chart representation */}
              <div className="absolute inset-0 bg-[url('data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjE1MCIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj48ZyBmaWxsPSJub25lIiBzdHJva2U9IiMzSDIzRjYiIHN0cm9rZS13aWR0aD0iMiI+PHBhdGggZD0iTTAgNTBMMjAwIDUwTDIwMCAxNTBMMCgxNTBaaT0wIg48L2c+PC9zdmc+')] opacity-10" />
              <div className="flex items-end h-full gap-1">
                {[30, 60, 40, 80, 55, 70, 45, 85, 65, 90, 50, 75].map((h, i) => (
                  <div key={i} className={`w-full bg-[#3B82F6]/30 rounded-t-sm transition-all duration-300 hover:bg-[#3B82F6] ${i === 5 ? 'bg-[#3B82F6]' : ''}`} style={{ height: `${h}%` }} />
                ))}
              </div>
              <div className="absolute bottom-0 end-0 w-full p-2 flex justify-between text-xs text-[#64748B] bg-[#080D18]/80 backdrop-blur">
                <span>00:00</span>
                <span>04:00</span>
                <span>08:00</span>
                <span>12:00</span>
                <span>16:00</span>
                <span>20:00</span>
              </div>
            </div>
          </div>

          <div className="card p-6 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-white">{t('الحوادث الأخيرة')}</h3>
              <button className="text-xs text-[#3B82F6] hover:text-[#60A5FA]">{t('عرض الكل →')}</button>
            </div>
            <div className="space-y-3">
              {incidents.map((inc) => (
                <div key={inc.id} className="flex items-center justify-between p-3 rounded-lg bg-[#111C2E]/50 border border-[#1E2A3E]/50 hover:bg-[#111C2E] transition-colors">
                  <div className="flex items-center gap-3">
                    <span className={`w-2 h-2 rounded-full ${inc.severity === 'Critical' ? 'bg-[#F43F5E]' : inc.severity === t('عالي') ? 'bg-[#F59E0B]' : inc.severity === t('متوسط') ? 'bg-[#FBBF24]' : 'bg-[#3B82F6]'}`} />
                    <div>
                      <p className="text-sm font-medium text-white truncate w-32">{inc.title}</p>
                      <p className="text-xs text-[#64748B]">{inc.assignedTo}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <span className={`text-xs font-medium px-2 py-0.5 rounded ${SEVERITY_COLORS[inc.severity.toLowerCase()] || SEVERITY_COLORS.medium}`}>
                      {inc.severity}
                    </span>
                    <span className="text-xs text-[#64748B]">{inc.time}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Column: Insights + Threat Sources + Agent Health + System Health */}
        <div className="space-y-6">
          <div className="card p-6 glass rounded-2xl shadow-card">
            <h3 className="text-lg font-bold text-white mb-4">{t('إحصائيات الشدة')}</h3>
            <div className="grid grid-cols-2 gap-4">
              {[
                { label: t('منخفض'), value: '52.1%', color: 'text-[#3B82F6]' },
                { label: t('متوسط'), value: '34.7%', color: 'text-[#FBBF24]' },
                { label: t('عالي'), value: '9.8%', color: 'text-[#F59E0B]' },
                { label: t('حرج'), value: '3.4%', color: 'text-[#F43F5E]' },
              ].map((item, i) => (
                <div key={i} className="p-4 rounded-xl bg-[#111C2E] border border-[#1E2A3E]">
                  <div className="flex justify-between items-start mb-2">
                    <span className="text-sm text-[#94A3B8]">{item.label}</span>
                    <span className={`${item.color} text-sm font-bold`}>{item.value}</span>
                  </div>
                  <div className="h-2 w-full bg-[#1E2A3E] rounded-full mt-2 overflow-hidden">
                    <div className={`h-full ${item.color.replace('text', 'bg')}`} style={{ width: item.value }} />
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-6 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-white">{t('حالة الوكلاء')}</h3>
              <span className="flex items-center gap-1 px-2 py-1 rounded bg-[#10B981]/10 text-[#10B981] text-xs border border-[#10B981]/20">
                <span className="w-2 h-2 rounded-full bg-[#10B981]" /> {t('جميع الوكلاء نشطون')}
              </span>
            </div>
            <div className="space-y-3">
              {agents.map((agent, i) => (
                <div key={i} className="flex items-center justify-between p-3 rounded-xl bg-[#111C2E]/50 border border-[#1E2A3E]/50">
                  <div className="flex items-center gap-3">
                    <div className={`w-8 h-8 rounded-lg ${agent.status === 'online' ? 'bg-[#10B981]/20 text-[#10B981]' : agent.status === 'warning' ? 'bg-[#F59E0B]/20 text-[#F59E0B]' : 'bg-[#64748B]/20 text-[#64748B]'}`}>
                      <Server className="w-4 h-4" />
                    </div>
                    <div>
                      <p className="text-sm font-medium text-white">{agent.name}</p>
                      <p className="text-xs text-[#64748B]">{agent.heartbeat}</p>
                    </div>
                  </div>
                  <div className="flex gap-2">
                    <div className="w-16 h-2 bg-[#1E2A3E] rounded-full overflow-hidden">
                      <div className={`h-full bg-[#3B82F6] rounded-full`} style={{ width: agent.cpu }} />
                    </div>
                    <span className="text-xs text-[#64748B] w-10 text-right">{agent.cpu}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="card p-6 glass rounded-2xl shadow-card">
            <h3 className="text-lg font-bold text-white mb-4">{t('صحة النظام')}</h3>
            <div className="grid grid-cols-2 gap-4">
              {systemHealth.map((item, i) => (
                <div key={i} className="p-4 rounded-xl bg-[#111C2E] border border-[#1E2A3E]">
                  <div className="flex justify-between mb-2">
                    <span className="text-sm text-[#94A3B8]">{item.label}</span>
                    <span className={item.status === 'online' ? 'text-[#10B981]' : 'text-[#F59E0B]'}>
                      {item.status === 'online' ? t('متصل') : t('تحذير')}
                    </span>
                  </div>
                  <div className="flex items-baseline gap-1">
                    <span className="text-2xl font-bold text-white">{item.value}</span>
                    <span className="text-xs text-[#64748B]">{t('من 100%')}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}