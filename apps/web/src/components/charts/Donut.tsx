interface Slice { label: string; value: number; color: string }

export default function Donut({ slices }: { slices: Slice[] }) {
  const total = slices.reduce((s, x) => s + x.value, 0);
  const r = 40;
  const c = 2 * Math.PI * r;
  let offset = 0;
  return (
    <svg viewBox="0 0 120 120" className="w-32 h-32" role="img" aria-label="Severity distribution">
      <circle cx="60" cy="60" r={r} fill="none" stroke="#1E2A3E" strokeWidth="14" />
      {total > 0 &&
        slices.map((s) => {
          const len = (s.value / total) * c;
          const el = (
            <circle
              key={s.label}
              cx="60" cy="60" r={r} fill="none" stroke={s.color} strokeWidth="14"
              strokeDasharray={`${len} ${c - len}`} strokeDashoffset={-offset}
              transform="rotate(-90 60 60)"
            />
          );
          offset += len;
          return el;
        })}
      <text x="60" y="66" textAnchor="middle" fill="#F8FAFC" fontSize="22" fontWeight="700">{total}</text>
    </svg>
  );
}