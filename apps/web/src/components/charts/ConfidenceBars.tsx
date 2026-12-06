export default function ConfidenceBars({ items }: { items: { label: string; value: number }[] }) {
  return (
    <div className="space-y-3">
      {items.map((it) => (
        <div key={it.label}>
          <div className="flex justify-between text-xs mb-1">
            <span className="text-[#94A3B8] font-mono">{it.label}</span>
            <span className="text-white">{Math.round(it.value * 100)}%</span>
          </div>
          <div className="h-1.5 bg-[#1E2A3E] rounded-full overflow-hidden">
            <div className="h-full rounded-full bg-[#2DD4BF]" style={{ width: `${it.value * 100}%` }} />
          </div>
        </div>
      ))}
    </div>
  );
}