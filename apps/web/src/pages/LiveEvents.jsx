import React, { useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import {
  Bell,
  Search,
  Filter,
  Play,
  Pause,
  RefreshCw,
  ExternalLink,
  ChevronLeft,
  ChevronRight,
  Code,
  Layers,
  ShieldAlert,
} from 'lucide-react';

const EVENTS = [
  { id: '1', time: '20:45:32', severity: 'critical', type: 'Suspicious Login', sourceIp: '185.199.110.72', asset: 'web-server', rawLog: '<134>Nov 18 20:45:32 sshd[1234]: Failed password for invalid user from 185.199.110.72 port 55452', normalized: { level: 12, rule: 'SSH brute force', srcIp: '185.199.110.72', dstHost: 'web-server' } },
  { id: '2', time: '20:45:31', severity: 'high', type: 'Brute Force Attempt', sourceIp: '192.168.1.45', asset: 'linux-server', rawLog: 'Brute force detected on sshd daemon', normalized: { level: 10, rule: 'Brute force', srcIp: '192.168.1.45', dstHost: 'linux-server' } },
  { id: '3', time: '20:45:29', severity: 'medium', type: 'Port Scan', sourceIp: '10.0.0.23', asset: 'network', rawLog: 'TCP port scan detected', normalized: { level: 6, rule: 'Port scan', srcIp: '10.0.0.23', dstHost: 'network' } },
  { id: '4', time: '20:45:27', severity: 'low', type: 'User Login', sourceIp: '172.16.0.12', asset: 'dc-server', rawLog: 'User admin logged in', normalized: { level: 3, rule: 'Login success', srcIp: '172.16.0.12', dstHost: 'dc-server' } },
  { id: '5', time: '20:45:24', severity: 'high', type: 'Malware Activity', sourceIp: '185.199.110.72', asset: 'workstation', rawLog: 'Trojan execution signature detected', normalized: { level: 11, rule: 'Malware detected', srcIp: '185.199.110.72', dstHost: 'workstation' } },
];

export default function LiveEvents() {
  const { t } = useLanguage();
  const [selectedEvent, setSelectedEvent] = useState(EVENTS[0]);
  const [isPlaying, setIsPlaying] = useState(true);

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{t('الأحداث المباشرة')}</h1>
          <p className="text-[#94A3B8] text-sm">{t('أحداث الأمان في الوقت الفعلي من Wazuh')}</p>
        </div>
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 px-3 py-1.5 bg-[#10B981]/10 rounded-xl border border-[#10B981]/30 text-[#10B981] text-xs font-bold">
            <span className="w-2 h-2 rounded-full bg-[#10B981] animate-pulse" />
            {t('مباشر (142 حدث/ثانية)')}
          </div>
          <button
            onClick={() => setIsPlaying(!isPlaying)}
            className="flex items-center gap-2 px-4 py-2 bg-[#111C2E] border border-[#1E2A3E] rounded-xl text-[#94A3B8] hover:text-white transition-colors text-sm"
          >
            {isPlaying ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
            {isPlaying ? t('إيقاف التحديث') : t('تشغيل التحديث')}
          </button>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-4">
          <div className="card p-4 glass rounded-2xl flex items-center justify-between gap-4">
            <div className="relative flex-1">
              <Search className="absolute start-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[#64748B]" />
              <input
                type="text"
                placeholder={t("البحث في الأحداث...")}
                className="w-full ps-10 pe-4 py-2 bg-[#080D18] border border-[#1E2A3E] rounded-xl text-sm text-white focus:outline-none focus:border-[#3B82F6]"
              />
            </div>
            <select className="px-3 py-2 bg-[#080D18] border border-[#1E2A3E] rounded-xl text-sm text-[#94A3B8]">
              <option>{t('جميع الشدات')}</option>
              <option>{t('حرج')}</option>
              <option>{t('عالي')}</option>
              <option>{t('متوسط')}</option>
            </select>
          </div>

          <div className="card glass rounded-2xl overflow-hidden shadow-card">
            <div className="overflow-x-auto">
              <table className="w-full text-right border-collapse">
                <thead className="bg-[#0C1423]">
                  <tr className="text-[#64748B] text-xs border-b border-[#1E2A3E]">
                    <th className="p-4 font-semibold">{t('الوقت')}</th>
                    <th className="p-4 font-semibold">{t('الشدة')}</th>
                    <th className="p-4 font-semibold">{t('نوع الحدث')}</th>
                    <th className="p-4 font-semibold">{t('المصدر IP')}</th>
                    <th className="p-4 font-semibold">{t('الأصل')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#1E2A3E]/50">
                  {EVENTS.map((evt) => (
                    <tr
                      key={evt.id}
                      onClick={() => setSelectedEvent(evt)}
                      className={`hover:bg-[#1E2A3E]/30 cursor-pointer transition-colors ${selectedEvent.id === evt.id ? 'bg-[#3B82F6]/10' : ''}`}
                    >
                      <td className="p-4 font-mono text-sm text-white">{evt.time}</td>
                      <td className="p-4">
                        <span className={`px-2 py-0.5 rounded text-xs font-bold ${evt.severity === 'critical' ? 'bg-[#F43F5E]/10 text-[#F43F5E]' : evt.severity === 'high' ? 'bg-[#F59E0B]/10 text-[#F59E0B]' : 'bg-[#3B82F6]/10 text-[#3B82F6]'}`}>
                          {evt.severity}
                        </span>
                      </td>
                      <td className="p-4 text-sm font-medium text-white">{evt.type}</td>
                      <td className="p-4 font-mono text-sm text-[#3B82F6]">{evt.sourceIp}</td>
                      <td className="p-4 text-sm text-[#94A3B8]">{evt.asset}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div className="space-y-4">
          <div className="card p-6 glass rounded-2xl shadow-card space-y-4">
            <h3 className="text-lg font-bold text-white border-b border-[#1E2A3E] pb-3">{t('تفاصيل الحدث')}</h3>
            <div>
              <p className="text-xs text-[#64748B] uppercase font-semibold mb-1">{t('السجل الخام (Raw Log)')}</p>
              <pre className="p-3 bg-[#080D18] border border-[#1E2A3E] rounded-xl text-xs font-mono text-[#F59E0B] whitespace-pre-wrap overflow-x-auto">
                {selectedEvent.rawLog}
              </pre>
            </div>
            <div>
              <p className="text-xs text-[#64748B] uppercase font-semibold mb-1">{t('الحدث الموحد (Normalized)')}</p>
              <div className="p-3 bg-[#080D18] border border-[#1E2A3E] rounded-xl text-xs font-mono text-white space-y-1">
                <p>{t('مستوى:')} <span className="text-[#3B82F6]">{selectedEvent.normalized.level}</span></p>
                <p>{t('القاعدة:')} <span className="text-[#10B981]">{selectedEvent.normalized.rule}</span></p>
                <p>{t('المصدر:')} <span className="text-[#A78BFA]">{selectedEvent.normalized.srcIp}</span></p>
                <p>{t('الهدف:')} <span className="text-[#F43F5E]">{selectedEvent.normalized.dstHost}</span></p>
              </div>
            </div>
            <button className="w-full py-3 bg-[#3B82F6] text-white rounded-xl font-medium hover:bg-[#2563EB] transition-colors shadow-glow-blue flex items-center justify-center gap-2">
              <ShieldAlert className="w-4 h-4" /> {t('بدء التحقيق للحدث')}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}