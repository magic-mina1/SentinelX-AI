export default function GlobeBackdrop() {
  const lat = [-60, -30, 0, 30, 60];
  const lon = [0, 30, 60, 90, 120, 150];
  return (
    <svg
      viewBox="0 0 400 400"
      aria-hidden="true"
      className="pointer-events-none absolute -right-24 -top-24 w-[520px] h-[520px] opacity-25"
    >
      <defs>
        <radialGradient id="globeGlow" cx="50%" cy="50%" r="50%">
          <stop offset="0%" stopColor="#2DD4BF" stopOpacity="0.25" />
          <stop offset="100%" stopColor="#2DD4BF" stopOpacity="0" />
        </radialGradient>
      </defs>
      <circle cx="200" cy="200" r="190" fill="url(#globeGlow)" />
      <circle cx="200" cy="200" r="150" fill="none" stroke="#2DD4BF" strokeOpacity="0.5" />
      {lat.map((d) => {
        const y = 200 - 150 * Math.sin((d * Math.PI) / 180);
        const rx = 150 * Math.cos((d * Math.PI) / 180);
        return <ellipse key={d} cx="200" cy={y} rx={rx} ry={rx * 0.12} fill="none" stroke="#2DD4BF" strokeOpacity="0.3" />;
      })}
      {lon.map((d) => (
        <ellipse key={d} cx="200" cy="200" rx={150 * Math.abs(Math.cos((d * Math.PI) / 180))} ry="150" fill="none" stroke="#2DD4BF" strokeOpacity="0.3" />
      ))}
    </svg>
  );
}