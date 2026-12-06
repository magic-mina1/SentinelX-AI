interface GaugeProps { value: number; max?: number; label: string; color?: string }

export default function Gauge({ value, max = 100, label, color = "#2DD4BF" }: GaugeProps) {
  const pct = Math.max(0, Math.min(1, value / max));
  const r = 80;
  const arc = Math.PI * r;
  return (
    <div className="flex flex-col items-center">
      <svg viewBox="0 0 200 120" className="w-full max-w-[260px]" role="img" aria-label={`${label}: ${value}`}>
        <path d="M 20 100 A 80 80 0 0 1 180 100" fill="none" stroke="#1E2A3E" strokeWidth="14" strokeLinecap="round" />
        <path
          d="M 20 100 A 80 80 0 0 1 180 100"
          fill="none"
          stroke={color}
          strokeWidth="14"
          strokeLinecap="round"
          strokeDasharray={`${arc * pct} ${arc}`}
          style={{ filter: `drop-shadow(0 0 6px ${color})` }}
        />
        <text x="100" y="92" textAnchor="middle" fill="#F8FAFC" fontSize="34" fontWeight="700">{value}</text>
      </svg>
      <p className="text-xs text-[#94A3B8] -mt-2">{label}</p>
    </div>
  );
}