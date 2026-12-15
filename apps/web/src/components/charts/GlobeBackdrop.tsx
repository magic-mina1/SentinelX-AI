import { hexWithAlpha, useChartColors } from "@/lib/chartColors";

/**
 * Decorative hero globe for the SOC Overview center stage.
 * Strictly decorative (aria-hidden): no attack arcs, dots, or geolocation markers,
 * because Wazuh telemetry in SentinelX AI has no geolocation coordinates.
 */
export default function GlobeBackdrop({ className = "" }: { className?: string }) {
  const palette = useChartColors();
  const lat = [-60, -35, -15, 0, 15, 35, 60];
  const lon = [0, 30, 60, 90, 120, 150];

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none select-none flex items-center justify-center ${className}`}
    >
      <div className="relative w-64 h-64 sm:w-72 sm:h-72 flex items-center justify-center">
        <div
          className="absolute inset-0 rounded-full blur-2xl opacity-35 motion-safe:animate-pulse-slow"
          style={{
            background:
              "radial-gradient(circle, " + hexWithAlpha(palette.accent, 0.38) + " 0%, " + hexWithAlpha(palette.accent, 0.08) + " 55%, transparent 75%)",
          }}
        />
        <svg
          viewBox="0 0 360 360"
          className="w-full h-full motion-safe:animate-[spin_60s_linear_infinite]"
          style={{ filter: `drop-shadow(0 0 24px ${hexWithAlpha(palette.accent, 0.22)})` }}
        >
          <defs>
            <radialGradient id="heroGlobeGlow" cx="50%" cy="45%" r="55%">
              <stop offset="0%" stopColor={palette.accent} stopOpacity="0.22" />
              <stop offset="65%" stopColor={palette.info} stopOpacity="0.06" />
              <stop offset="100%" stopColor={palette.canvas} stopOpacity="0" />
            </radialGradient>
          </defs>

          <circle cx="180" cy="180" r="158" fill="url(#heroGlobeGlow)" />
          <circle
            cx="180"
            cy="180"
            r="138"
            fill="none"
            stroke={palette.accent}
            strokeWidth="1.25"
            strokeOpacity="0.55"
          />
          <circle
            cx="180"
            cy="180"
            r="152"
            fill="none"
            stroke={palette.accent}
            strokeWidth="0.75"
            strokeDasharray="4 6"
            strokeOpacity="0.3"
          />

          {lat.map((d) => {
            const y = 180 - 138 * Math.sin((d * Math.PI) / 180);
            const rx = 138 * Math.cos((d * Math.PI) / 180);
            return (
              <ellipse
                key={`lat-${d}`}
                cx="180"
                cy={y}
                rx={rx}
                ry={Math.max(2, rx * 0.14)}
                fill="none"
                stroke={palette.accent}
                strokeWidth="0.85"
                strokeOpacity={d === 0 ? 0.45 : 0.25}
              />
            );
          })}

          {lon.map((d) => (
            <ellipse
              key={`lon-${d}`}
              cx="180"
              cy="180"
              rx={Math.max(4, 138 * Math.abs(Math.cos((d * Math.PI) / 180)))}
              ry="138"
              fill="none"
              stroke={palette.accent}
              strokeWidth="0.85"
              strokeOpacity="0.26"
            />
          ))}
        </svg>
      </div>
    </div>
  );
}
