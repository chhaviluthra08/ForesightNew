"use client";

import { motion, useReducedMotion } from "framer-motion";
import { ShieldCheck, TrendingUp } from "lucide-react";

const horizonMarkers = [
  { label: "30 days", note: "Near-term cash window" },
  { label: "60 days", note: "Working-capital band" },
  { label: "90 days", note: "Quarterly outlook" },
];

export function HeroVisual() {
  const reduce = useReducedMotion();

  return (
    <div className="relative min-w-0">
      <div className="relative overflow-hidden rounded-2xl border border-line bg-gradient-to-br from-[#eaf1fb] via-[#f1eefb] to-surface p-4 shadow-[0_32px_70px_-40px_rgba(18,26,43,0.45)] sm:p-8">
        {/* Soft abstract atmospheric orbs */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-16 -right-14 h-56 w-56 rounded-full bg-lavender/80 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-20 -left-12 h-60 w-60 rounded-full bg-blue-soft/90 blur-3xl"
        />

        {/* Top floating status strip */}
        <div className="relative z-10 flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex items-center gap-2 rounded-full border border-line/90 bg-surface/90 px-3 py-1 text-xs font-medium text-foreground shadow-xs backdrop-blur-sm">
            <span className="h-2 w-2 rounded-full bg-accent" />
            Illustrative Forecast Preview
          </div>
          <span className="rounded-full border border-line/80 bg-surface/80 px-2.5 py-1 text-[11px] font-medium text-muted">
            Example only
          </span>
        </div>

        {/* Main inner glass forecast panel */}
        <motion.div
          initial={reduce ? false : { opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
          className="relative z-10 mt-5 rounded-xl border border-line/90 bg-surface/95 p-5 shadow-[0_14px_34px_-24px_rgba(18,26,43,0.35)] backdrop-blur-sm"
        >
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <p className="text-[11px] font-medium tracking-[0.14em] text-muted uppercase">
                Example cash-flow trajectory
              </p>
              <p className="mt-1 font-serif text-xl tracking-tight text-foreground">
                Historical vs. 30 / 60 / 90-day projection
              </p>
            </div>
            <span className="inline-flex items-center gap-1 rounded-md bg-blue-soft/75 px-2 py-0.5 text-[11px] font-medium text-foreground">
              <TrendingUp className="h-3.5 w-3.5 text-accent" />
              90% uncertainty band
            </span>
          </div>

          {/* Crisp SVG chart with shaded uncertainty interval */}
          <div className="mt-4">
            <svg
              viewBox="0 0 420 150"
              className="h-36 w-full overflow-visible"
              role="img"
              aria-label="Illustrative example forecast curve showing 30, 60, and 90 day horizons"
            >
              <defs>
                <linearGradient id="foresightBand" x1="0" y1="0" x2="1" y2="0">
                  <stop offset="0%" stopColor="#d9e7f8" stopOpacity="0.85" />
                  <stop offset="100%" stopColor="#e4dff8" stopOpacity="0.9" />
                </linearGradient>
              </defs>

              {/* Horizontal grid lines */}
              <line x1="8" y1="32" x2="412" y2="32" stroke="#e6e1d8" strokeDasharray="3 4" />
              <line x1="8" y1="76" x2="412" y2="76" stroke="#e6e1d8" strokeDasharray="3 4" />
              <line x1="8" y1="120" x2="412" y2="120" stroke="#e6e1d8" strokeDasharray="3 4" />

              {/* Today divider */}
              <line x1="192" y1="14" x2="192" y2="132" stroke="#cbd5e1" strokeDasharray="4 4" />

              {/* Forecast uncertainty band */}
              <path
                d="M192 78 C240 62, 285 44, 332 48 C365 50, 390 36, 410 30 L410 92 C386 94, 360 100, 330 96 C285 90, 240 88, 192 78 Z"
                fill="url(#foresightBand)"
              />

              {/* Historical solid line */}
              <path
                d="M12 104 C56 96, 92 72, 134 86 C158 94, 174 82, 192 78"
                fill="none"
                stroke="#141c2b"
                strokeWidth="2.4"
                strokeLinecap="round"
              />

              {/* Projected dashed line */}
              <path
                d="M192 78 C240 72, 286 64, 332 70 C364 74, 388 64, 410 58"
                fill="none"
                stroke="#36598a"
                strokeWidth="2.4"
                strokeDasharray="6 5"
                strokeLinecap="round"
              />

              {/* Horizon anchor dots */}
              <circle cx="192" cy="78" r="4" fill="#141c2b" />
              <circle cx="264" cy="68" r="4" fill="#36598a" />
              <circle cx="336" cy="70" r="4" fill="#36598a" />
              <circle cx="408" cy="58" r="4" fill="#36598a" />
            </svg>
          </div>

          {/* 30 / 60 / 90-day labels */}
          <div className="mt-3 grid grid-cols-1 gap-2.5 border-t border-line pt-3.5 sm:grid-cols-3">
            {horizonMarkers.map((item) => (
              <div
                key={item.label}
                className="rounded-lg border border-line/80 bg-background/70 px-3 py-2"
              >
                <p className="text-xs font-semibold text-foreground">
                  {item.label}
                </p>
                <p className="mt-0.5 text-[11px] leading-4 text-muted">
                  {item.note}
                </p>
              </div>
            ))}
          </div>
        </motion.div>

        {/* Bottom floating cards */}
        <div className="relative z-10 mt-4 grid gap-3 sm:grid-cols-2">
          <motion.div
            initial={reduce ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.12, ease: [0.22, 1, 0.36, 1] }}
            className="rounded-xl border border-line/90 bg-surface/95 p-4 shadow-xs"
          >
            <p className="text-[11px] font-medium tracking-[0.12em] text-accent uppercase">
              Backtested selection
            </p>
            <p className="mt-1.5 text-sm font-medium text-foreground">
              MA · Holt-Winters · SARIMAX · XGBoost
            </p>
            <p className="mt-1 text-xs leading-5 text-muted">
              Selected chronologically by out-of-sample WAPE and RMSE.
            </p>
          </motion.div>

          <motion.div
            initial={reduce ? false : { opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.7, delay: 0.2, ease: [0.22, 1, 0.36, 1] }}
            className="rounded-xl border border-line/90 bg-surface/95 p-4 shadow-xs"
          >
            <div className="flex items-center gap-1.5 text-[11px] font-medium tracking-[0.12em] text-accent uppercase">
              <ShieldCheck className="h-3.5 w-3.5" />
              Example Risk Signal
            </div>
            <p className="mt-1.5 text-sm font-medium text-foreground">
              Evidence-backed alerts only
            </p>
            <p className="mt-1 text-xs leading-5 text-muted">
              Sample display only — real alerts appear after your records are
              processed.
            </p>
          </motion.div>
        </div>

        <p className="relative z-10 mt-4 text-center text-[11px] leading-5 text-muted">
          Illustrative interface preview. No financial figures or predictions are
          shown until you upload and confirm your own records.
        </p>
      </div>
    </div>
  );
}
