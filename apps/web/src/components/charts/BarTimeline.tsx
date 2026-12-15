import { useState } from "react";
import { useChartColors } from "@/lib/chartColors";

export interface TimelineBucket {
  label: string;
  value: number;
  rangeLabel?: string;
}

interface BarTimelineProps {
  data: TimelineBucket[];
  color?: string;
  ariaLabel?: string;
  pulseNew?: boolean;
}

export default function BarTimeline({
  data,
  color,
  ariaLabel = "Security events timeline (UTC)",
  pulseNew = false,
}: BarTimelineProps) {
  const palette = useChartColors();
  const barColor = color ?? palette.accent;
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const max = Math.max(1, ...data.map((d) => d.value));
  const activeItem = activeIdx !== null ? data[activeIdx] : null;

  return (
    <div className="relative">
      <div className="h-6 mb-1 flex items-center justify-between text-xs">
        {activeItem ? (
          <div className="inline-flex items-center gap-2 px-2 py-0.5 rounded bg-canvas/90 border border-accent/40 text-content font-mono">
            <span className="text-accent">{activeItem.rangeLabel || activeItem.label} UTC</span>
            <span aria-hidden="true">·</span>
            <span>{activeItem.value}</span>
          </div>
        ) : (
          <span className="text-[11px] text-dim">
            {data.length > 0 ? `${data[0].label} – ${data[data.length - 1].label} UTC` : ""}
          </span>
        )}
      </div>

      <div
        className={`flex items-end gap-0.5 h-40 pt-2 w-full ${pulseNew ? "motion-safe:animate-pulse" : ""}`}
        role="img"
        aria-label={ariaLabel}
      >
        {data.map((d, idx) => {
          const isActive = activeIdx === idx;
          const heightPct = d.value > 0 ? Math.max(6, (d.value / max) * 100) : 4;
          return (
            <button
              key={`${d.label}-${idx}`}
              type="button"
              tabIndex={0}
              onMouseEnter={() => setActiveIdx(idx)}
              onMouseLeave={() => setActiveIdx((cur) => (cur === idx ? null : cur))}
              onFocus={() => setActiveIdx(idx)}
              onBlur={() => setActiveIdx((cur) => (cur === idx ? null : cur))}
              aria-label={`${d.rangeLabel || d.label} UTC: ${d.value}`}
              className="flex-1 min-w-0 flex flex-col justify-end h-full group relative focus:outline-none focus-visible:ring-1 focus-visible:ring-accent rounded-sm"
            >
              <div
                className="w-full rounded-t-sm transition-all duration-300 motion-reduce:transition-none"
                style={{
                  height: `${heightPct}%`,
                  background: isActive ? palette.accentSoft : barColor,
                  opacity: d.value ? (isActive ? 1 : 0.85) : 0.16,
                  boxShadow: isActive && d.value > 0 ? "0 0 10px rgb(var(--accent) / 0.5)" : "none",
                }}
              />
            </button>
          );
        })}
      </div>

      <div className="flex justify-between text-[10px] text-muted mt-2 font-mono">
        <span>{data[0]?.label ?? ""}</span>
        <span>{data[Math.floor(data.length / 2)]?.label ?? ""}</span>
        <span>{data[data.length - 1]?.label ?? ""}</span>
      </div>

      {/* Screen-reader accessible data table */}
      <table className="sr-only">
        <caption>{ariaLabel}</caption>
        <thead>
          <tr>
            <th>Time (UTC)</th>
            <th>Events</th>
          </tr>
        </thead>
        <tbody>
          {data.map((d, idx) => (
            <tr key={`sr-${d.label}-${idx}`}>
              <td>{d.rangeLabel || d.label}</td>
              <td>{d.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
