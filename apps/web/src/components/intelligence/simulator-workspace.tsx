"use client";

import { SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ScenarioComparisonChart } from "@/components/charts/scenario-comparison-chart";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { simulateScenario } from "@/lib/intelligence/api";
import type { ScenarioRecord } from "@/lib/intelligence/types";
import { createClient } from "@/lib/supabase/client";

function formatMoney(amount: number | null | undefined, currency: string): string {
  if (amount === null || amount === undefined) return "—";
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(amount);
  } catch {
    return `${currency} ${amount.toFixed(0)}`;
  }
}

export function SimulatorWorkspace({
  businessId,
  businessName,
  currency,
  hasBaselineForecast,
  initialScenarios,
}: {
  businessId: string;
  businessName: string;
  currency: string;
  hasBaselineForecast: boolean;
  initialScenarios: ScenarioRecord[];
}) {
  const [name, setName] = useState("Receivables & cost stress test");
  const [revPct, setRevPct] = useState(0);
  const [expPct, setExpPct] = useState(0);
  const [custDelay, setCustDelay] = useState(0);
  const [suppDelay, setSuppDelay] = useState(0);
  const [saveRun, setSaveRun] = useState(true);

  const [savedRuns, setSavedRuns] = useState<ScenarioRecord[]>(initialScenarios);
  const [activeScenario, setActiveScenario] = useState<ScenarioRecord | null>(
    initialScenarios[0] ?? null,
  );
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSimulate(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setRunning(true);
    try {
      const supabase = createClient();
      const { data, error: sessionErr } = await supabase.auth.getSession();
      if (sessionErr || !data.session?.access_token) {
        throw new Error("Session expired. Please sign in again.");
      }

      const result = await simulateScenario(
        businessId,
        {
          name: name.trim() || "Custom scenario",
          revenue_change_pct: revPct,
          expense_change_pct: expPct,
          customer_payment_delay_days: custDelay,
          supplier_payment_reschedule_days: suppDelay,
          save_run: saveRun,
        },
        data.session.access_token,
        90,
      );
      setActiveScenario(result);
      if (saveRun && result.id) {
        setSavedRuns((prev) => [result, ...prev]);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not run scenario simulation.",
      );
    } finally {
      setRunning(false);
    }
  }

  if (!hasBaselineForecast) {
    return (
      <section className="max-w-2xl rounded-lg border border-line bg-surface p-6 sm:p-8">
        <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
          Scenario simulator
        </p>
        <h2 className="mt-3 font-serif text-3xl tracking-tight">
          Generate a baseline forecast for {businessName} first
        </h2>
        <p className="mt-4 text-sm leading-7 text-muted">
          The simulator modifies underlying revenue, expense, and working-capital
          timing assumptions and recalculates your forecast. Generate a baseline
          forecast first so scenarios have a verified reference.
        </p>
        <div className="mt-6">
          <Button asChild>
            <Link href={`/workspace/${businessId}/forecast`}>
              Go to forecast
            </Link>
          </Button>
        </div>
      </section>
    );
  }

  const hasBalanceSeries = Boolean(
    activeScenario?.comparison_points.some(
      (p) => p.baseline_cash_balance !== null,
    ),
  );

  return (
    <div className="space-y-10">
      <section className="grid gap-8 lg:grid-cols-[minmax(0,0.95fr)_minmax(0,1.05fr)]">
        <form
          onSubmit={(e) => void handleSimulate(e)}
          className="space-y-6 rounded-lg border border-line bg-surface p-6 sm:p-8"
        >
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-5 w-5 text-accent" />
            <h2 className="font-serif text-2xl tracking-tight">
              Modify underlying assumptions
            </h2>
          </div>
          <p className="text-sm leading-6 text-muted">
            Adjust revenue growth/contraction, expense shifts, and payment timing.
            Foresight refits the forecasting engine on the modified inputs rather
            than overriding final totals directly.
          </p>

          <div>
            <Label htmlFor="scenario-name">Scenario label</Label>
            <Input
              id="scenario-name"
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={100}
              className="mt-1.5"
            />
          </div>

          <div className="space-y-4">
            <div>
              <div className="flex justify-between text-sm">
                <Label htmlFor="sim-rev">Revenue change</Label>
                <span className="font-medium text-accent">
                  {revPct > 0 ? `+${revPct}%` : `${revPct}%`}
                </span>
              </div>
              <input
                id="sim-rev"
                type="range"
                min={-50}
                max={100}
                step={5}
                value={revPct}
                onChange={(e) => setRevPct(Number(e.target.value))}
                className="mt-2 w-full accent-[#3c5e86]"
              />
            </div>

            <div>
              <div className="flex justify-between text-sm">
                <Label htmlFor="sim-exp">Expense change</Label>
                <span className="font-medium text-accent">
                  {expPct > 0 ? `+${expPct}%` : `${expPct}%`}
                </span>
              </div>
              <input
                id="sim-exp"
                type="range"
                min={-50}
                max={100}
                step={5}
                value={expPct}
                onChange={(e) => setExpPct(Number(e.target.value))}
                className="mt-2 w-full accent-[#3c5e86]"
              />
            </div>

            <div>
              <div className="flex justify-between text-sm">
                <Label htmlFor="sim-cust">Customer payment delay</Label>
                <span className="font-medium text-accent">
                  +{custDelay} days
                </span>
              </div>
              <input
                id="sim-cust"
                type="range"
                min={0}
                max={60}
                step={5}
                value={custDelay}
                onChange={(e) => setCustDelay(Number(e.target.value))}
                className="mt-2 w-full accent-[#3c5e86]"
              />
            </div>

            <div>
              <div className="flex justify-between text-sm">
                <Label htmlFor="sim-supp">Supplier payment reschedule</Label>
                <span className="font-medium text-accent">
                  +{suppDelay} days
                </span>
              </div>
              <input
                id="sim-supp"
                type="range"
                min={0}
                max={60}
                step={5}
                value={suppDelay}
                onChange={(e) => setSuppDelay(Number(e.target.value))}
                className="mt-2 w-full accent-[#3c5e86]"
              />
            </div>
          </div>

          <label className="flex items-center gap-2.5 text-sm text-muted">
            <input
              type="checkbox"
              checked={saveRun}
              onChange={(e) => setSaveRun(e.target.checked)}
              className="h-4 w-4 rounded border-line accent-[#141c2b]"
            />
            Save this scenario run to business history
          </label>

          {error ? (
            <p className="text-sm text-danger" role="alert">
              {error}
            </p>
          ) : null}

          <Button type="submit" disabled={running}>
            {running ? "Recalculating models..." : "Recalculate scenario"}
          </Button>
        </form>

        <div className="space-y-6">
          {!activeScenario ? (
            <div className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <h3 className="font-serif text-2xl tracking-tight">
                Baseline vs. simulated comparison
              </h3>
              <p className="mt-3 text-sm leading-6 text-muted">
                Adjust any assumption on the left and click &ldquo;Recalculate
                scenario&rdquo; to inspect the 30, 60, and 90-day impact on net
                cash flow and ending cash balance.
              </p>
            </div>
          ) : (
            <>
              <div className="grid gap-4 sm:grid-cols-3">
                {(["30", "60", "90"] as const).map((hKey) => {
                  const comp = activeScenario.baseline_summary[hKey];
                  if (!comp) return null;
                  return (
                    <div
                      key={hKey}
                      className="rounded-lg border border-line bg-surface p-5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-medium tracking-wider text-accent uppercase">
                          {comp.horizon_days}d delta
                        </span>
                        <Badge
                          variant={
                            comp.simulated_shortage ? "lavender" : "neutral"
                          }
                        >
                          {comp.simulated_shortage ? "Shortage" : "Covered"}
                        </Badge>
                      </div>
                      <p
                        className={`mt-2 font-serif text-2xl ${
                          comp.net_cash_flow_delta < 0
                            ? "text-danger"
                            : "text-foreground"
                        }`}
                      >
                        {comp.net_cash_flow_delta >= 0 ? "+" : ""}
                        {formatMoney(comp.net_cash_flow_delta, currency)}
                      </p>
                      <p className="mt-1 text-xs text-muted">
                        Net cash flow impact
                      </p>
                      <dl className="mt-3 space-y-1 border-t border-line pt-3 text-xs">
                        <div className="flex justify-between">
                          <dt className="text-muted">Baseline</dt>
                          <dd>
                            {formatMoney(comp.baseline_net_cash_flow, currency)}
                          </dd>
                        </div>
                        <div className="flex justify-between">
                          <dt className="text-muted">Simulated</dt>
                          <dd className="font-medium">
                            {formatMoney(
                              comp.simulated_net_cash_flow,
                              currency,
                            )}
                          </dd>
                        </div>
                      </dl>
                    </div>
                  );
                })}
              </div>

              <section className="rounded-lg border border-line bg-surface p-6">
                <h3 className="mb-1 font-serif text-xl tracking-tight">
                  {activeScenario.name}
                </h3>
                <p className="mb-4 text-xs text-muted">
                  Dashed line: baseline forecast · Solid line: recalculated
                  scenario ({hasBalanceSeries ? "cash balance" : "net cash flow"})
                </p>
                <ScenarioComparisonChart
                  points={activeScenario.comparison_points}
                  currency={currency}
                  mode={hasBalanceSeries ? "cash_balance" : "net_cash_flow"}
                />
                {activeScenario.methodology_notes.length > 0 ? (
                  <ul className="mt-4 space-y-1 border-t border-line pt-4 text-xs leading-5 text-muted">
                    {activeScenario.methodology_notes.map((note) => (
                      <li key={note}>{note}</li>
                    ))}
                  </ul>
                ) : null}
              </section>
            </>
          )}
        </div>
      </section>

      {savedRuns.length > 0 ? (
        <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
          <h3 className="font-serif text-xl tracking-tight">
            Saved scenario runs
          </h3>
          <ul className="mt-4 divide-y divide-line border-t border-line">
            {savedRuns.map((run, idx) => (
              <li
                key={run.id ?? `${run.name}-${idx}`}
                className="flex flex-col gap-2 py-3.5 sm:flex-row sm:items-center sm:justify-between"
              >
                <div>
                  <p className="text-sm font-medium text-foreground">
                    {run.name}
                  </p>
                  <p className="text-xs text-muted">
                    Revenue {run.assumptions.revenue_change_pct}% · Expenses{" "}
                    {run.assumptions.expense_change_pct}% · Customer delay +
                    {run.assumptions.customer_payment_delay_days}d · Supplier +
                    {run.assumptions.supplier_payment_reschedule_days}d
                  </p>
                </div>
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setActiveScenario(run)}
                >
                  Inspect
                </Button>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
