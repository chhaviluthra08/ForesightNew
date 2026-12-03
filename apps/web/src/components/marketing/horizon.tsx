const bands = [
  { label: "30 days", d: "M8 36 C 48 34, 70 18, 112 22 S 176 40, 232 28" },
  { label: "60 days", d: "M8 36 C 40 30, 78 42, 120 30 S 184 16, 232 24" },
  { label: "90 days", d: "M8 28 C 52 30, 86 44, 128 36 S 188 22, 232 32" },
];

export function Horizon() {
  return (
    <aside className="rounded-lg border border-line bg-surface/90 p-6 shadow-[0_24px_50px_-36px_rgba(20,28,43,0.55)] sm:p-8">
      <p className="text-xs font-medium tracking-[0.18em] text-muted uppercase">
        Forecast horizon
      </p>
      <p className="mt-3 font-serif text-2xl tracking-tight">
        Thirty, sixty, ninety.
      </p>
      <ol className="mt-8 space-y-5">
        {bands.map((band) => (
          <li key={band.label} className="grid grid-cols-[4.5rem_1fr] items-center gap-3">
            <span className="text-sm text-muted">{band.label}</span>
            <svg viewBox="0 0 240 56" className="h-12 w-full" aria-hidden="true">
              <path
                d={band.d}
                fill="none"
                stroke="#3c5e86"
                strokeWidth="1.5"
                strokeLinecap="round"
              />
            </svg>
          </li>
        ))}
      </ol>
      <p className="mt-6 border-t border-line pt-5 text-sm leading-6 text-muted">
        A drawing of the horizon, with no amounts. Figures appear only after your
        own records are read and confirmed.
      </p>
    </aside>
  );
}
