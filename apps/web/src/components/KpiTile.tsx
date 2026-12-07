import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import type { LucideIcon } from "lucide-react";

interface KpiTileProps {
  label: string;
  value: number | null | undefined;
  hint?: string;
  to: string;
  icon: LucideIcon;
  accentClass?: string;
  loading?: boolean;
  unavailableLabel: string;
}

export default function KpiTile({
  label,
  value,
  hint,
  to,
  icon: Icon,
  accentClass = "text-[#2DD4BF]",
  loading = false,
  unavailableLabel,
}: KpiTileProps) {
  const [displayValue, setDisplayValue] = useState<number>(value ?? 0);
  const hasAnimatedRef = useRef(false);

  useEffect(() => {
    if (value === null || value === undefined) return;

    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    if (hasAnimatedRef.current || prefersReduced) {
      setDisplayValue(value);
      hasAnimatedRef.current = true;
      return;
    }

    hasAnimatedRef.current = true;
    const duration = 500;
    const start = performance.now();
    let raf = 0;

    const tick = (now: number) => {
      const progress = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - progress, 3);
      setDisplayValue(Math.round(value * eased));
      if (progress < 1) {
        raf = requestAnimationFrame(tick);
      }
    };

    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [value]);

  return (
    <Link
      to={to}
      className="card p-4 glass rounded-2xl shadow-card hover:border-[#2DD4BF]/50 focus:outline-none focus-visible:ring-2 focus-visible:ring-[#2DD4BF] transition-all block"
    >
      <div className="flex items-center justify-between gap-3 mb-3">
        <div
          className={`w-9 h-9 rounded-xl bg-[#08131A] border border-[#17292F] flex items-center justify-center ${accentClass}`}
        >
          <Icon className="w-4 h-4" aria-hidden="true" />
        </div>
        {hint && <span className="text-[11px] text-[#94A3B8]">{hint}</span>}
      </div>

      <p className="text-[#94A3B8] text-xs font-medium mb-1">{label}</p>
      {loading ? (
        <div className="h-8 w-20 skeleton" aria-hidden="true" />
      ) : value === null || value === undefined ? (
        <span className="text-sm font-medium text-[#94A3B8]">{unavailableLabel}</span>
      ) : (
        <span className="text-2xl font-bold text-[#F8FAFC] tabular-nums">{displayValue}</span>
      )}
    </Link>
  );
}
