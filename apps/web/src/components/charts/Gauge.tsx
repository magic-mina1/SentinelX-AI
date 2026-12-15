import { useChartColors, type ChartColors } from "@/lib/chartColors";

interface GaugeProps {
  value: number;
  max?: number;
  label: string;
  bandLabel?: string;
}

/** Severity thresholds matching backend risk engine: <35 low, 35-64 medium, 65-84 high, >=85 critical */
export function getRiskBandColor(score: number, colors?: Partial<ChartColors>): string {
  if (score >= 85) return colors?.danger ?? "#F43F5E";
  if (score >= 65) return colors?.warning ?? "#F59E0B";
  if (score >= 35) return colors?.warningSoft ?? "#FBBF24";
  return colors?.accent ?? "#2DD4BF";
}

export default function Gauge({ value, max = 100, label, bandLabel }: GaugeProps) {
  const palette = useChartColors();
  const clamped = Math.max(0, Math.min(max, value));
  const pct = clamped / max;
  const r = 76;
  const arc = Math.PI * r;
  const color = getRiskBandColor(clamped, palette);
  // Needle angle: -90deg (left, 0) to +90deg (right, 100)
  const needleDeg = -90 + pct * 180;

  return (
    <div className="flex flex-col items-center">
      <svg
        viewBox="0 0 200 124"
        className="w-full max-w-[240px]"
        role="img"
        aria-label={`${label}: ${clamped} / ${max}${bandLabel ? ` (${bandLabel})` : ""}`}
      >
        <path
          d="M 24 102 A 76 76 0 0 1 176 102"
          fill="none"
          stroke={palette.line}
          strokeWidth="12"
          strokeLinecap="round"
        />
        <path
          d="M 24 102 A 76 76 0 0 1 176 102"
          fill="none"
          stroke={color}
          strokeWidth="12"
          strokeLinecap="round"
          strokeDasharray={`${arc * pct} ${arc}`}
          className="transition-all duration-700 motion-reduce:transition-none"
          style={{ filter: `drop-shadow(0 0 6px ${color})` }}
        />

        {/* Animated needle */}
        <g
          transform={`translate(100, 102) rotate(${needleDeg})`}
          className="transition-transform duration-700 ease-out motion-reduce:transition-none"
        >
          <line x1="0" y1="0" x2="0" y2="-56" stroke={palette.content} strokeWidth="2.5" strokeLinecap="round" />
          <circle cx="0" cy="0" r="5" fill={color} stroke={palette.canvas} strokeWidth="2" />
        </g>

        <text x="100" y="84" textAnchor="middle" fill={palette.content} fontSize="28" fontWeight="700">
          {clamped}
        </text>
        {bandLabel && (
          <text x="100" y="118" textAnchor="middle" fill={color} fontSize="11" fontWeight="600">
            {bandLabel}
          </text>
        )}
      </svg>
      <p className="text-xs text-muted mt-1 text-center">{label}</p>
    </div>
  );
}
