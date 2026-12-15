import { useState } from "react";
import { useChartColors } from "@/lib/chartColors";

export interface DonutSlice {
  key: string;
  label: string;
  value: number;
  color: string;
}

interface DonutProps {
  slices: DonutSlice[];
  selectedKey?: string | null;
  onSelect?: (key: string | null) => void;
  ariaLabel?: string;
  totalLabel?: string;
}

export default function Donut({
  slices,
  selectedKey = null,
  onSelect,
  ariaLabel = "Incident severity distribution",
  totalLabel = "Total",
}: DonutProps) {
  const palette = useChartColors();
  const [hoveredKey, setHoveredKey] = useState<string | null>(null);
  const total = slices.reduce((s, x) => s + x.value, 0);
  const r = 42;
  const c = 2 * Math.PI * r;

  const activeKey = hoveredKey ?? selectedKey;
  const activeSlice = activeKey ? slices.find((s) => s.key === activeKey) : null;
  const activePct =
    activeSlice && total > 0 ? Math.round((activeSlice.value / total) * 100) : null;

  let offset = 0;

  return (
    <div className="relative flex flex-col items-center">
      <svg viewBox="0 0 120 120" className="w-32 h-32" role="img" aria-label={ariaLabel}>
        <circle cx="60" cy="60" r={r} fill="none" stroke={palette.line} strokeWidth="13" />
        {total > 0 &&
          slices.map((s) => {
            const len = (s.value / total) * c;
            const currentOffset = offset;
            offset += len;
            if (s.value <= 0) return null;

            const isHighlighted = activeKey === s.key;
            const isDimmed = activeKey !== null && activeKey !== s.key;

            return (
              <circle
                key={s.key}
                cx="60"
                cy="60"
                r={r}
                fill="none"
                stroke={s.color}
                strokeWidth={isHighlighted ? 16 : 13}
                strokeDasharray={`${len} ${c - len}`}
                strokeDashoffset={-currentOffset}
                transform="rotate(-90 60 60)"
                opacity={isDimmed ? 0.45 : 1}
                tabIndex={onSelect ? 0 : undefined}
                role={onSelect ? "button" : undefined}
                aria-pressed={onSelect ? selectedKey === s.key : undefined}
                aria-label={`${s.label}: ${s.value} (${Math.round((s.value / total) * 100)}%)`}
                className={`${onSelect ? "cursor-pointer" : ""} transition-all duration-200 motion-reduce:transition-none focus:outline-none`}
                onMouseEnter={() => setHoveredKey(s.key)}
                onMouseLeave={() => setHoveredKey((cur) => (cur === s.key ? null : cur))}
                onFocus={() => setHoveredKey(s.key)}
                onBlur={() => setHoveredKey((cur) => (cur === s.key ? null : cur))}
                onClick={() => onSelect?.(selectedKey === s.key ? null : s.key)}
                onKeyDown={(e) => {
                  if (onSelect && (e.key === "Enter" || e.key === " ")) {
                    e.preventDefault();
                    onSelect(selectedKey === s.key ? null : s.key);
                  }
                }}
              />
            );
          })}

        <text x="60" y="57" textAnchor="middle" fill={palette.content} fontSize="20" fontWeight="700">
          {activeSlice ? activeSlice.value : total}
        </text>
        <text x="60" y="72" textAnchor="middle" fill={palette.muted} fontSize="9">
          {activeSlice && activePct !== null ? `${activeSlice.label} (${activePct}%)` : totalLabel}
        </text>
      </svg>

      {/* Screen-reader accessible summary table */}
      <table className="sr-only">
        <caption>{ariaLabel}</caption>
        <thead>
          <tr>
            <th>Severity</th>
            <th>Count</th>
            <th>Percentage</th>
          </tr>
        </thead>
        <tbody>
          {slices.map((s) => (
            <tr key={`sr-${s.key}`}>
              <td>{s.label}</td>
              <td>{s.value}</td>
              <td>{total > 0 ? `${Math.round((s.value / total) * 100)}%` : "0%"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
