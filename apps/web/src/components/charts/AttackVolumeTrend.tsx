import { useState } from "react";
import type { TimelineBucket } from "./BarTimeline";
import { useChartColors } from "@/lib/chartColors";

interface AttackVolumeTrendProps {
  data: TimelineBucket[];
  color?: string;
  ariaLabel?: string;
  caption?: string;
}

/**
 * SVG area chart showing total attack volume across time buckets.
 * Decorative axis labels; interactive hover/focus tooltip per bucket.
 * Uses the same buckets as BarTimeline (no new API call).
 */
export default function AttackVolumeTrend({
  data,
  color,
  ariaLabel = "Attack volume trend (UTC)",
  caption,
}: AttackVolumeTrendProps) {
  const palette = useChartColors();
  const lineColor = color ?? palette.accent;
  const [activeIdx, setActiveIdx] = useState<number | null>(null);
  const activeItem = activeIdx !== null ? data[activeIdx] : null;
  const max = Math.max(1, ...data.map((d) => d.value));
  const total = data.reduce((s, d) => s + d.value, 0);

  const W = 300;
  const H = 96;
  const PAD = 4;
  const n = data.length;

  const points =
    n > 0
      ? data.map((d, i) => {
          const x = n === 1 ? W / 2 : PAD + (i / (n - 1)) * (W - 2 * PAD);
          const y = H - PAD - (d.value / max) * (H - 2 * PAD);
          return { x, y, d };
        })
      : [];

  const linePath = points.map((p, i) => `${i === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
  const areaPath =
    points.length > 0
      ? `${linePath} L ${points[points.length - 1].x} ${H - PAD} L ${points[0].x} ${H - PAD} Z`
      : "";

  return (
    <div className="relative">
      <div className="h-5 mb-1 flex items-center justify-between text-[11px]">
        {activeItem ? (
          <div className="inline-flex items-center gap-2 px-2 py-0.5 rounded bg-canvas/90 border border-accent/40 text-content font-mono">
            <span className="text-accent">{activeItem.rangeLabel || activeItem.label} UTC</span>
            <span aria-hidden="true">·</span>
            <span>{activeItem.value}</span>
          </div>
        ) : (
          <span className="text-dim font-mono">
            {total} {caption ?? "events"}
          </span>
        )}
      </div>

      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full h-24"
        role="img"
        aria-label={ariaLabel}
        preserveAspectRatio="none"
      >
        <defs>
          <linearGradient id="attackVolumeFill" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor={lineColor} stopOpacity="0.35" />
            <stop offset="100%" stopColor={lineColor} stopOpacity="0" />
          </linearGradient>
        </defs>

        {[0.25, 0.5, 0.75].map((f) => (
          <line
            key={f}
            x1={PAD}
            x2={W - PAD}
            y1={H - PAD - f * (H - 2 * PAD)}
            y2={H - PAD - f * (H - 2 * PAD)}
            stroke={palette.line}
            strokeWidth="0.5"
            strokeDasharray="2 3"
          />
        ))}

        {areaPath && (
          <path
            d={areaPath}
            fill="url(#attackVolumeFill)"
            className="motion-safe:animate-fade-in"
          />
        )}

        {linePath && (
          <path
            d={linePath}
            fill="none"
            stroke={lineColor}
            strokeWidth="1.5"
            strokeLinejoin="round"
            strokeLinecap="round"
            style={{ filter: `drop-shadow(0 0 4px ${lineColor}80)` }}
          />
        )}

        {points.map((p, i) => {
          const isActive = activeIdx === i;
          return (
            <g key={`pt-${i}`}>
              <circle
                cx={p.x}
                cy={p.y}
                r={isActive ? 3.5 : 2}
                fill={isActive ? palette.accentSoft : lineColor}
                className="transition-all duration-150 motion-reduce:transition-none"
              />
              <rect
                x={p.x - (W - 2 * PAD) / (2 * Math.max(1, n - 1))}
                y={0}
                width={(W - 2 * PAD) / Math.max(1, n - 1)}
                height={H}
                fill="transparent"
                tabIndex={0}
                role="button"
                aria-label={`${p.d.rangeLabel || p.d.label} UTC: ${p.d.value}`}
                onMouseEnter={() => setActiveIdx(i)}
                onMouseLeave={() => setActiveIdx((cur) => (cur === i ? null : cur))}
                onFocus={() => setActiveIdx(i)}
                onBlur={() => setActiveIdx((cur) => (cur === i ? null : cur))}
                className="focus:outline-none cursor-pointer"
              />
            </g>
          );
        })}
      </svg>

      <div className="flex justify-between text-[10px] text-muted mt-1 font-mono">
        <span>{data[0]?.label ?? ""}</span>
        <span>{data[Math.floor(n / 2)]?.label ?? ""}</span>
        <span>{data[n - 1]?.label ?? ""}</span>
      </div>

      <table className="sr-only">
        <caption>{ariaLabel}</caption>
        <thead>
          <tr>
            <th>Time (UTC)</th>
            <th>Events</th>
          </tr>
        </thead>
        <tbody>
          {data.map((d, i) => (
            <tr key={`sr-${d.label}-${i}`}>
              <td>{d.rangeLabel || d.label}</td>
              <td>{d.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}