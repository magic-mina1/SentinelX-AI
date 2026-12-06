interface BarTimelineProps { data: { label: string; value: number }[]; color?: string }

export default function BarTimeline({ data, color = "#2DD4BF" }: BarTimelineProps) {
  const max = Math.max(1, ...data.map((d) => d.value));
  return (
    <div>
      <div className="flex items-end gap-1 h-40" role="img" aria-label="Events per hour">
        {data.map((d) => (
          <div key={d.label} className="flex-1 flex flex-col justify-end h-full group relative">
            <div
              className="w-full rounded-t-sm min-h-[2px]"
              style={{ height: `${(d.value / max) * 100}%`, background: color, opacity: d.value ? 0.9 : 0.15 }}
            />
            {d.value > 0 && (
              <span className="absolute -top-5 left-1/2 -translate-x-1/2 text-[10px] text-white opacity-0 group-hover:opacity-100">
                {d.value}
              </span>
            )}
          </div>
        ))}
      </div>
      <div className="flex justify-between text-[10px] text-[#64748B] mt-2 font-mono">
        <span>{data[0]?.label}</span>
        <span>{data[data.length - 1]?.label}</span>
      </div>
    </div>
  );
}