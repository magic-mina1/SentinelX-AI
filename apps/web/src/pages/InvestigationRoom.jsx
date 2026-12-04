import React, { useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import {
  Bot,
  ShieldAlert,
  FileText,
  Network,
  GitCommitHorizontal as Timeline,
  CheckCircle2,
  AlertCircle,
  Clock,
  Copy,
  Search,
  Copy as CopyIcon,
  ExternalLink,
  Activity,
  Play,
  Square as Stop,
  User,
  ShieldCheck,
  Layers,
  Mic,
} from 'lucide-react';






export default function InvestigationRoom() {
  const { t } = useLanguage();
  const AGENTS = [
    {
      id: 'log-analyst',
      name: t('محلل السجلات'),
      role: t('تحليل السجلات الأمنية واستخراج المؤشرات'),
      status: 'completed',
      progress: 100,
      result: t('تم استخراج 45 سجل أمني مرتبط'),
      time: '02:14',
      icon: Bot,
    },
    {
      id: 'correlation',
      name: t('مرابط الأحداث'),
      role: t('ربط الأحداث وتحديد الأنماط المشبوهة'),
      status: 'completed',
      progress: 100,
      result: t('تم ربط 12 حادثة مع مؤشر compromised IP'),
      time: '01:58',
      icon: Layers,
    },
    {
      id: 'threat-hunter',
      name: t('صياد التهديدات'),
      role: t('البحث عن التهديدات المتقدمة والخبيثة'),
      status: 'running',
      progress: 65,
      result: t('جاري التحليل...'),
      time: '03:12',
      icon: ShieldAlert,
    },
    {
      id: 'incident-analyst',
      name: t('محلل الحوادث'),
      role: t('تقييم درجة الخطورة وتصنيف الحادثة'),
      status: 'pending',
      progress: 0,
      result: t('في الانتظار'),
      time: '-',
      icon: ShieldCheck,
    },
    {
      id: 'response-advisor',
      name: t('مستشار الاستجابة'),
      role: t('توصية بالإجراءات والاستجابة الفورية'),
      status: 'pending',
      progress: 0,
      result: t('في الانتظار'),
      time: '-',
      icon: Mic,
    },
  ];
  const EVIDENCE = [
    {
      id: 'EVT-001',
      source: 'Wazuh Agent-01',
      type: 'Log',
      description: t('فشل تسجيل دخول SSH متكرر من IP مشبوه'),
      timestamp: '2026-12-04 14:42:00',
      confidence: '98%',
      status: 'confirmed',
    },
    {
      id: 'EVT-002',
      source: 'Firewall-Edge',
      type: 'Network',
      description: t('حركة شبكة خارجية غير معتادة إلى 185.199.110.72'),
      timestamp: '2026-12-04 14:43:15',
      confidence: '94%',
      status: 'confirmed',
    },
    {
      id: 'EVT-003',
      source: 'AI Hypothesis',
      type: 'Hypothesis',
      description: t('احتمال وجود باب خلفي على الخادم Linux'),
      timestamp: '2026-12-04 14:45:00',
      confidence: '65%',
      status: 'hypothesis',
    },
    {
      id: 'EVT-004',
      source: 'Endpoint',
      type: 'File',
      description: t('ملف تنفيذي مشبوه في مجلد /tmp'),
      timestamp: '2026-12-04 14:46:30',
      confidence: '88%',
      status: 'confirmed',
    },
  ];
  const TIMELINE = [
    { event: t('الحدث الأولي'), status: 'completed', time: '14:42:00', desc: t('تلقى تنبيه SSH من Wazuh') },
    { event: t('ربط الأحداث'), status: 'completed', time: '14:43:00', desc: t('تم ربط الحدث مع حركة الشبكة') },
    { event: t('صيد التهديدات'), status: 'running', time: '14:45:00', desc: t('بدء التحليل العميق للخادم') },
    { event: t('جمع الأدلة'), status: 'pending', time: '14:47:00', desc: t('جمع الأدلة الرقمية من الخادم') },
    { event: t('تحليل الحادثة'), status: 'pending', time: '14:49:00', desc: t('تقييم الخطورة وتحديد التأثير') },
    { event: t('توصية الاستجابة'), status: 'pending', time: '14:51:00', desc: t('اقتراح إجراءات الاستجابة') },
  ];
  const IOGS = [
    { type: 'IP Address', value: '185.199.110.72', category: t('مشبوه'), action: 'block' },
    { type: 'Domain', value: 'malicious-c2.com', category: t('قائد وتحكم'), action: 'block' },
    { type: 'File Hash', value: 'a1b2c3d4e5f6...', category: t('برمجيات خبيثة'), action: 'quarantine' },
    { type: 'File', value: '/tmp/backdoor.sh', category: t('مشبوه'), action: 'delete' },
  ];
  const MITRE_TECHNIQUES = [
    { id: 'T1566', name: t('تصيد إلكتروني مستهدف'), tactic: t('الوصول الأولي'), confidence: '92%' },
    { id: 'T1190', name: t('استغلال تطبيق عام'), tactic: t('الوصول الأولي'), confidence: '88%' },
    { id: 'T1071', name: t('بروتوكول طبقة التطبيق'), tactic: t('التحكم بالأمر والتحكم'), confidence: '95%' },
  ];

  const [copied, setCopied] = useState(null);

  const handleCopy = (id) => {
    setCopied(id);
    setTimeout(() => setCopied(null), 2000);
  };

  return (
    <div className="space-y-6 animate-fade-in">
      {/* Case Header */}
      <div className="card p-6 glass rounded-3xl shadow-card border border-[#2A374C] relative overflow-hidden">
        <div className="absolute top-0 start-0 w-64 h-64 bg-[#3B82F6]/10 rounded-full blur-3xl -ms-32 -mt-32" />
        <div className="relative z-10 flex flex-col lg:flex-row lg:items-start justify-between gap-6 mb-6">
          <div className="flex-1">
            <div className="flex items-center gap-3 mb-2">
              <span className="px-3 py-1 rounded-full bg-[#F43F5E]/10 border border-[#F43F5E]/30 text-[#F43F5E] text-xs font-bold">
                {t('حالة حرجة')}
              </span>
              <span className="px-3 py-1 rounded-full bg-[#10B981]/10 border border-[#10B981]/30 text-[#10B981] text-xs font-bold">
                {t('ثقة 94%')}
              </span>
            </div>
            <h1 className="text-3xl font-bold text-white mb-1">{t('تحقيق حادثة #INC-1047')}</h1>
            <p className="text-[#64748B] text-sm">{t('محاولة SSH متعددة مع حركة شبكة مشبوهة — تحقيق ذكي باستخدام الوكلاء المتعددين')}</p>
          </div>
          <div className="flex items-end gap-4">
            <div className="text-right">
              <div className="text-3xl font-bold text-white">92</div>
              <div className="text-xs text-[#64748B]">{t('درجة المخاطر / 100')}</div>
            </div>
            <div className="w-20 h-20 rounded-full border-8 border-[#1E2A3E] border-t-[#F43F5E] flex items-center justify-center relative">
              <div className="absolute inset-0 rounded-full border-4 border-transparent border-t-[#3B82F6] animate-[spin_3s_linear_infinite]" />
              <span className="text-xs font-bold text-white">92%</span>
            </div>
            <div className="text-right">
              <div className="text-2xl font-bold text-[#3B82F6]">12</div>
              <div className="text-xs text-[#64748B]">{t('قطعة دليل')}</div>
            </div>
          </div>
        </div>

        {/* Meta Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
          <div className="p-4 rounded-xl bg-[#111C2E]/50 border border-[#1E2A3E]/50">
            <p className="text-xs text-[#64748B] uppercase font-semibold mb-1">{t('نوع الحادثة')}</p>
            <p className="text-sm font-medium text-white">{t('محاولة اختراق SSH')}</p>
          </div>
          <div className="p-4 rounded-xl bg-[#111C2E]/50 border border-[#1E2A3E]/50">
            <p className="text-xs text-[#64748B] uppercase font-semibold mb-1">{t('المحلل المسؤول')}</p>
            <p className="text-sm font-medium text-white">{t('أحمد مستطا')}</p>
          </div>
          <div className="p-4 rounded-xl bg-[#111C2E]/50 border border-[#1E2A3E]/50">
            <p className="text-xs text-[#64748B] uppercase font-semibold mb-1">{t('مدة التحقيق')}</p>
            <p className="text-sm font-medium text-white">{t('45 دقيقة')}</p>
          </div>
        </div>

        {/* Action Buttons */}
        <div className="flex items-center gap-3 pt-4 border-t border-[#1E2A3E]/50">
          <button className="flex items-center gap-2 px-5 py-2.5 bg-[#3B82F6] text-white rounded-xl font-medium hover:bg-[#2563EB] transition-colors shadow-glow-blue">
            <Play className="w-4 h-4" /> {t('بدء التحقيق')}
          </button>
          <button className="flex items-center gap-2 px-5 py-2.5 bg-[#111C2E] border border-[#1E2A3E] text-white rounded-xl font-medium hover:bg-[#14233A] transition-colors">
            <FileText className="w-4 h-4" /> {t('تصدير التقرير')}
          </button>
          <button className="flex items-center gap-2 px-5 py-2.5 bg-[#111C2E] border border-[#1E2A3E] text-[#94A3B8] rounded-xl font-medium hover:text-white hover:border-[#3B82F6] transition-colors">
            <Mic className="w-4 h-4" /> {t('طلب تدخل بشري')}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Left Column: Agent Orchestration + Timeline */}
        <div className="lg:col-span-1 space-y-6">
          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center gap-3 mb-5">
              <Bot className="w-5 h-5 text-[#3B82F6]" />
              <h3 className="text-lg font-bold text-white">{t('التنسيق الذكي للوكلاء')}</h3>
            </div>
            <div className="space-y-3">
              {AGENTS.map((agent) => {
                const statusColors = {
                  completed: 'bg-[#10B981]/10 text-[#10B981] border-[#10B981]/20',
                  running: 'bg-[#3B82F6]/10 text-[#3B82F6] border-[#3B82F6]/20 animate-pulse',
                  pending: 'bg-[#64748B]/10 text-[#64748B] border-[#64748B]/20',
                  failed: 'bg-[#F43F5E]/10 text-[#F43F5E] border-[#F43F5E]/20',
                };
                const statusIcons = {
                  completed: CheckCircle2,
                  running: Clock,
                  pending: AlertCircle,
                  failed: AlertCircle,
                };
                const StatusIcon = statusIcons[agent.status];
                return (
                  <div key={agent.id} className="p-3 rounded-xl bg-[#111C2E]/50 border border-[#1E2A3E]/50 hover:border-[#3B82F6]/50 transition-colors cursor-pointer">
                    <div className="flex items-start gap-3">
                      <div className={`w-9 h-9 rounded-lg flex items-center justify-center ${agent.status === 'completed' ? 'bg-[#10B981]/20 text-[#10B981]' : agent.status === 'running' ? 'bg-[#3B82F6]/20 text-[#3B82F6]' : 'bg-[#64748B]/20 text-[#64748B]'}`}>
                        <agent.icon className="w-5 h-5" />
                      </div>
                      <div className="flex-1">
                        <div className="flex items-center justify-between mb-1">
                          <p className="text-sm font-medium text-white">{agent.name}</p>
                          <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${statusColors[agent.status]}`}>
                            {agent.status === 'completed' ? t('مكتمل') : agent.status === 'running' ? t('جاري التشغيل') : t('في الانتظار')}
                          </span>
                        </div>
                        <p className="text-xs text-[#64748B]">{agent.role}</p>
                      </div>
                    </div>
                    <div className="w-full h-1.5 bg-[#1E2A3E] rounded-full mt-3 overflow-hidden">
                      <div className={`h-full rounded-full ${agent.status === 'completed' ? 'bg-[#10B981]' : agent.status === 'running' ? 'bg-[#3B82F6] animate-pulse' : 'bg-[#64748B]'}`} style={{ width: `${agent.progress}%` }} />
                    </div>
                    <div className="flex items-center justify-between mt-2">
                      <p className="text-xs text-[#94A3B8]">{agent.result}</p>
                      <span className="text-xs font-mono text-[#3B82F6]">{agent.time}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center gap-3 mb-5">
              <Timeline className="w-5 h-5 text-[#10B981]" />
              <h3 className="text-lg font-bold text-white">{t('مخطط التحقيق')}</h3>
            </div>
            <div className="relative space-y-6">
              {TIMELINE.map((item, i) => {
                const isLast = i === TIMELINE.length - 1;
                const statusColors = {
                  completed: 'text-[#10B981]',
                  running: 'text-[#3B82F6] animate-pulse',
                  pending: 'text-[#64748B]',
                };
                return (
                  <div key={item.event} className="relative pe-8">
                    {!isLast && (
                      <div className="absolute end-0 top-3 bottom-3 w-[1px] bg-[#1E2A3E]" />
                    )}
                    <div className="absolute end-[-8px] top-0 w-4 h-4 rounded-full border-2 border-[#111C2E] bg-[#111C2E]">
                      <div className={`w-2 h-2 rounded-full ${statusColors[item.status]}`} />
                    </div>
                    <div className="space-y-1">
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-xs font-medium text-white">{item.event}</span>
                        <span className={`text-[10px] font-bold px-2 py-0.5 rounded ${statusColors[item.status]}`}>
                          {item.status === 'completed' ? t('مكتمل') : item.status === 'running' ? t('جاري') : t('منتظر')}
                        </span>
                      </div>
                      <p className="text-xs text-[#64748B]">{item.desc}</p>
                      <span className="text-[10px] text-[#94A3B8] font-mono">{item.time}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </div>

        {/* Right Column: Graph + Evidence + MITRE + IoCs */}
        <div className="lg:col-span-3 space-y-6">
          {/* Investigation Graph */}
          <div className="card p-6 glass rounded-2xl shadow-card h-[500px] relative">
            <div className="flex items-center justify-between mb-6">
              <h3 className="text-lg font-bold text-white">{t('شبكة التحقيق')}</h3>
              <div className="flex gap-2">
                <button className="px-2 py-1 text-xs text-[#64748B] hover:text-white">{t('تكبير')}</button>
                <button className="px-2 py-1 text-xs text-[#64748B] hover:text-white">{t('إعادة تعيين')}</button>
              </div>
            </div>
            <div className="relative h-full w-full bg-[#080D18]/50 rounded-xl border border-[#1E2A3E] overflow-hidden">
              <svg className="w-full h-full" viewBox="0 0 800 500">
                {/* Network lines */}
                <line x1="200" y1="250" x2="350" y2="150" stroke="#3B82F6" strokeWidth="2" strokeOpacity="0.5" />
                <line x1="200" y1="250" x2="350" y2="250" stroke="#F43F5E" strokeWidth="2" strokeOpacity="0.5" />
                <line x1="200" y1="250" x2="350" y2="350" stroke="#3B82F6" strokeWidth="2" strokeOpacity="0.5" />
                <line x1="350" y1="150" x2="500" y2="250" stroke="#F43F5E" strokeWidth="2" strokeOpacity="0.5" />
                <line x1="350" y1="250" x2="500" y2="250" stroke="#A78BFA" strokeWidth="2" strokeOpacity="0.5" />
                <line x1="350" y1="350" x2="500" y2="250" stroke="#F43F5E" strokeWidth="2" strokeOpacity="0.5" />
                <line x1="500" y1="250" x2="650" y2="250" stroke="#10B981" strokeWidth="2" strokeOpacity="0.5" />

                {/* Nodes */}
                <circle cx="200" cy="250" r="12" fill="#F43F5E" />
                <circle cx="350" cy="150" r="10" fill="#3B82F6" />
                <circle cx="350" cy="250" r="14" fill="#F43F5E" stroke="#white" strokeWidth="2" />
                <circle cx="350" cy="350" r="10" fill="#3B82F6" />
                <circle cx="500" cy="250" r="10" fill="#A78BFA" />
                <circle cx="650" cy="250" r="10" fill="#10B981" />

                {/* Labels */}
                <text x="170" y="240" fill="#94A3B8" fontSize="12" textAnchor="end">{t('المهاجم')}</text>
                <text x="370" y="140" fill="#94A3B8" fontSize="12">{t('خادم Linux')}</text>
                <text x="370" y="240" fill="#white" fontSize="12" fontWeight="bold" textAnchor="start">185.199.110.72</text>
                <text x="370" y="340" fill="#94A3B8" fontSize="12">{t('حساب مستخدم')}</text>
                <text x="520" y="240" fill="#94A3B8" fontSize="12">{t('تقنيات MITRE')}</text>
                <text x="670" y="240" fill="#94A3B8" fontSize="12">{t('أدلة مؤكدة')}</text>

                {/* Animated pulse on IP node */}
                <circle cx="350" cy="250" r="14" fill="none" stroke="#F43F5E" strokeWidth="2" opacity="0.7">
                  <animate attributeName="r" values="14;20;14" dur="2s" repeatCount="indefinite" />
                  <animate attributeName="stroke-opacity" values="1;0;1" dur="2s" repeatCount="indefinite" />
                </circle>
              </svg>
              <div className="absolute bottom-4 start-4 flex gap-2">
                <div className="flex items-center gap-1">
                  <div className="w-2 h-2 rounded-full bg-[#F43F5E]" />
                  <span className="text-[10px] text-[#64748B]">{t('هدف الهجوم')}</span>
                </div>
                <div className="flex items-center gap-1">
                  <div className="w-2 h-2 rounded-full bg-[#3B82F6]" />
                  <span className="text-[10px] text-[#64748B]">{t('أصل الحادثة')}</span>
                </div>
                <div className="flex items-center gap-1">
                  <div className="w-2 h-2 rounded-full bg-[#A78BFA]" />
                  <span className="text-[10px] text-[#64748B]">MITRE ATT&CK</span>
                </div>
                <div className="flex items-center gap-1">
                  <div className="w-2 h-2 rounded-full bg-[#10B981]" />
                  <span className="text-[10px] text-[#64748B]">{t('دليل مؤكد')}</span>
                </div>
              </div>
            </div>
          </div>

          {/* Evidence Panel */}
          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center justify-between mb-4">
              <h3 className="text-lg font-bold text-white">{t('الأدلة الرقمية')}</h3>
              <span className="text-xs font-bold px-2 py-1 rounded bg-[#10B981]/10 text-[#10B981] border border-[#10B981]/20">{t('12 قطعة دليل')}</span>
            </div>
            <div className="space-y-3">
              {EVIDENCE.map((ev) => {
                const typeColors = {
                  confirmed: 'bg-[#10B981]/10 text-[#10B981] border-[#10B981]/20',
                  hypothesis: 'bg-[#F59E0B]/10 text-[#F59E0B] border-[#F59E0B]/20',
                  unknown: 'bg-[#64748B]/10 text-[#64748B] border-[#64748B]/20',
                };
                return (
                  <div key={ev.id} className="p-3 rounded-xl bg-[#111C2E]/50 border border-[#1E2A3E]/50">
                    <div className="flex items-start justify-between mb-2">
                      <div className="flex items-center gap-2">
                        <span className={`px-2 py-0.5 rounded text-[10px] font-bold border ${typeColors[ev.status]}`}>
                          {ev.status === 'confirmed' ? t('مؤكد') : ev.status === 'hypothesis' ? t('فرضية') : t('غير معروف')}
                        </span>
                        <span className="text-xs text-[#64748B]">{ev.type}</span>
                      </div>
                      <span className="text-[10px] font-mono text-[#94A3B8]">{ev.confidence}</span>
                    </div>
                    <p className="text-sm text-white leading-relaxed mb-2">{ev.description}</p>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2 text-xs text-[#64748B]">
                        <span>{ev.source}</span>
                        <span className="text-[#3B82F6]">{ev.timestamp}</span>
                      </div>
                      <button onClick={() => handleCopy(ev.id)} className="text-xs text-[#64748B] hover:text-[#3B82F6] transition-colors flex items-center gap-1">
                        {copied === ev.id ? t('تم النسخ') : <CopyIcon className="w-3 h-3" />}
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* MITRE ATT&CK */}
          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center gap-3 mb-4">
              <ShieldAlert className="w-5 h-5 text-[#A78BFA]" />
              <h3 className="text-lg font-bold text-white">{t('تقنيات MITRE ATT&CK')}</h3>
            </div>
            <div className="space-y-3">
              {MITRE_TECHNIQUES.map((tech) => (
                <div key={tech.id} className="flex items-center justify-between p-3 rounded-xl bg-[#111C2E]/50 border border-[#1E2A3E]/50">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-[#A78BFA]/20 flex items-center justify-center text-[#A78BFA]">
                      {tech.id}
                    </div>
                    <div>
                      <p className="text-sm font-medium text-white">{tech.name}</p>
                      <p className="text-xs text-[#64748B]">{tech.tactic}</p>
                    </div>
                  </div>
                  <span className="text-xs font-bold text-[#94A3B8]">{tech.confidence}</span>
                </div>
              ))}
            </div>
          </div>

          {/* IoCs */}
          <div className="card p-5 glass rounded-2xl shadow-card">
            <div className="flex items-center gap-3 mb-4">
              <ShieldCheck className="w-5 h-5 text-[#10B981]" />
              <h3 className="text-lg font-bold text-white">{t('مؤشرات الاختراق (IoCs)')}</h3>
            </div>
            <div className="space-y-3">
              {IOGS.map((ioc, i) => (
                <div key={ioc.type} className="flex items-center justify-between p-3 rounded-xl bg-[#111C2E]/50 border border-[#1E2A3E]/50">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg bg-[#111C2E] border border-[#1E2A3E] flex items-center justify-center text-[#3B82F6] font-mono text-xs">
                      {ioc.type.charAt(0)}
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium text-white truncate">{ioc.value}</p>
                      <span className={`text-xs font-bold px-2 py-0.5 rounded ${ioc.category === t('مشبوه') ? 'bg-[#F59E0B]/20 text-[#F59E0B]' : ioc.category === t('قائد وتحكم') ? 'bg-[#F43F5E]/20 text-[#F43F5E]' : 'bg-[#10B981]/20 text-[#10B981]'}`}>
                        {ioc.category}
                      </span>
                    </div>
                  </div>
                  <button onClick={() => handleCopy(ioc.value)} className="text-[#64748B] hover:text-[#3B82F6] transition-colors p-1">
                    {copied === ioc.value ? '✓' : <CopyIcon className="w-3 h-3" />}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}