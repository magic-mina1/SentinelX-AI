import React, { useEffect, useState } from 'react';
import { useLanguage } from '@/i18n/LanguageContext';
import { BarChart3, Download, Calendar, Filter, Loader2, AlertCircle } from 'lucide-react';
import { api } from '@/services/api';

// Simple SVG Line Chart
function LineChart({ data }) {
  if (!data || data.length === 0) return <div className="h-full flex items-center justify-center text-[#64748B]">No data available</div>;
  
  const max = Math.max(...data.map(d => Number(d.count) || 0), 1);
  const w = 500;
  const h = 150;
  const pad = 20;
  
  const points = data.map((d, i) => {
    const count = Number(d.count) || 0;
    // A single bucket has no span; centre it instead of dividing by zero.
    const x = data.length === 1
      ? w / 2
      : pad + (i / (data.length - 1)) * (w - 2 * pad);
    const y = h - pad - (count / max) * (h - 2 * pad);
    return { ...d, count, x, y };
  });
  
  const pathD = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x} ${p.y}`).join(' ');
  
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-full">
      <defs>
        <linearGradient id="lineGrad" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.2" />
          <stop offset="100%" stopColor="#2DD4BF" stopOpacity="0" />
        </linearGradient>
      </defs>
      <path d={`${pathD} L ${points[points.length - 1].x} ${h - pad} L ${points[0].x} ${h - pad} Z`} fill="url(#lineGrad)" />
      <path d={pathD} fill="none" stroke="#2DD4BF" strokeWidth="2" />
      {points.map((p, i) => (
        <g key={i}>
          <circle cx={p.x} cy={p.y} r="3" fill="#2DD4BF" />
          <text x={p.x} y={h - 5} textAnchor="middle" fill="#64748B" fontSize="10">{String(p.date ?? "").slice(5)}</text>
        </g>
      ))}
    </svg>
  );
}

// Simple SVG Bar Chart
function BarChart({ data }) {
  if (!data || data.length === 0) return <div className="h-full flex items-center justify-center text-[#64748B]">No data available</div>;
  
  const max = Math.max(...data.map(d => Number(d.count) || 0), 1);
  const w = 500;
  const h = 150;
  const pad = 20;
  const barW = Math.max(2, (w - 2 * pad) / data.length - 5);
  
  return (
    <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-full">
      {data.map((d, i) => {
        const barH = ((Number(d.count) || 0) / max) * (h - 2 * pad);
        const x = pad + i * ((w - 2 * pad) / data.length);
        const y = h - pad - barH;
        return (
          <g key={i}>
            <rect x={x} y={y} width={barW} height={barH} fill="#2DD4BF" rx="2" opacity="0.8" />
            <text x={x + barW / 2} y={h - 5} textAnchor="middle" fill="#64748B" fontSize="10">{d.ip ?? ""}</text>
          </g>
        );
      })}
    </svg>
  );
}

export default function ReportsAnalytics() {
  const { t } = useLanguage();
  const [trend, setTrend] = useState([]);
  const [sources, setSources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [exporting, setExporting] = useState(false);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [trendRes, sourcesRes] = await Promise.all([
          api.getIncidentTrend(),
          api.getThreatSources(),
        ]);
        setTrend(trendRes.trend || []);
        setSources(sourcesRes.sources || []);
      } catch (err) {
        setError('Failed to load report data. Please try again.');
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  const handleExport = async () => {
    setExporting(true);
    try {
      const data = await api.exportReport();
      const blob = new Blob([JSON.stringify(data.report, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `sentinelx-report-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      alert('Failed to export report.');
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-white">{t('التقارير والتحليلات')}</h1>
          <p className="text-[#94A3B8] text-sm">{t('تقارير اتجاهات التهديدات وأداء الاستجابة القابلة للتصدير')}</p>
        </div>
        <button
          onClick={handleExport}
          disabled={exporting}
          className="flex items-center gap-2 px-4 py-2 bg-[#0D9488] text-white rounded-xl text-sm font-medium hover:bg-[#0F766E] transition-colors shadow-glow-blue disabled:opacity-50"
        >
          {exporting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Download className="w-4 h-4" />}
          {exporting ? 'Exporting...' : t('تصدير التقرير الشهري')}
        </button>
      </div>

      {error && (
        <div className="p-4 bg-red-500/10 border border-red-500/30 rounded-xl flex items-center gap-3 text-red-400 text-sm">
          <AlertCircle className="w-5 h-5" /> {error}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Incident Trend */}
        <div className="card p-6 glass rounded-2xl shadow-card space-y-4">
          <h3 className="text-lg font-bold text-white flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-[#2DD4BF]" /> {t('اتجاه الحوادث الأمنية')}
          </h3>
          <div className="h-48 bg-[#050B0F] rounded-xl border border-[#17292F] p-2">
            {loading ? (
              <div className="w-full h-full flex items-center justify-center">
                <Loader2 className="w-8 h-8 text-[#2DD4BF] animate-spin" />
              </div>
            ) : (
              <LineChart data={trend} />
            )}
          </div>
        </div>

        {/* Threat Sources */}
        <div className="card p-6 glass rounded-2xl shadow-card space-y-4">
          <h3 className="text-lg font-bold text-white flex items-center gap-2">
            <Filter className="w-5 h-5 text-[#2DD4BF]" /> {t('توزيع مصادر التهديد')}
          </h3>
          <div className="h-48 bg-[#050B0F] rounded-xl border border-[#17292F] p-2">
            {loading ? (
              <div className="w-full h-full flex items-center justify-center">
                <Loader2 className="w-8 h-8 text-[#2DD4BF] animate-spin" />
              </div>
            ) : (
              <BarChart data={sources} />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}