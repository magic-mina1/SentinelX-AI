export interface ConfidenceItem {
  id: string;
  label: string;
  value: number;
}

export default function ConfidenceBars({
  items,
  ariaLabel = "AI ATT&CK technique confidence",
}: {
  items: ConfidenceItem[];
  ariaLabel?: string;
}) {
  return (
    <div className="space-y-3" role="img" aria-label={ariaLabel}>
      {items.map((it) => {
        const pct = Math.max(0, Math.min(100, Math.round(it.value * 100)));
        return (
          <div key={it.id}>
            <div className="flex justify-between gap-2 text-xs mb-1">
              <span className="text-[#CBD5E1] font-mono truncate" title={it.label}>
                {it.label}
              </span>
              <span className="text-[#F8FAFC] font-semibold shrink-0">{pct}%</span>
            </div>
            <div className="h-1.5 bg-[#17292F] rounded-full overflow-hidden">
              <div
                className="h-full rounded-full bg-[#2DD4BF] transition-all duration-500 motion-reduce:transition-none"
                style={{ width: `${pct}%` }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
}
