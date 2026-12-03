"use client";

import { AlertTriangle, BarChart3, RefreshCw, Sparkles } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ForecastBandChart } from "@/components/charts/forecast-band-chart";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { generateForecast } from "@/lib/intelligence/api";
import type {
  BacktestMetricRow,
  ForecastRecord,
} from "@/lib/intelligence/types";
import type { MonthlySummaryRow } from "@/lib/processing/types";
import { createClient } from "@/lib/supabase/client";

function formatMoney(amount: number | null, currency: string): string {
  if (amount === null) return "—";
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

function BacktestTable({
  title,
  rows,
  currency,
}: {
  title: string;
  rows: BacktestMetricRow[];
  currency: string;
}) {
  if (!rows || rows.length === 0) return null;

  return (
    <div className="space-y-3">
      <h4 className="font-serif text-lg tracking-tight">{title}</h4>
      <div className="overflow-x-auto rounded-md border border-line">
        <table className="min-w-full divide-y divide-line text-left text-sm">
          <thead className="bg-background/80 text-xs uppercase tracking-wider text-muted">
            <tr>
              <th className="px-4 py-2.5">Model</th>
              <th className="px-4 py-2.5 text-right">WAPE</th>
              <th className="px-4 py-2.5 text-right">MAE</th>
              <th className="px-4 py-2.5 text-right">RMSE</th>
              <th className="px-4 py-2.5 text-right">Bias</th>
              <th className="px-4 py-2.5 text-right">Val pts</th>
              <th className="px-4 py-2.5">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line bg-surface">
            {rows.map((row) => (
              <tr key={row.model_name}>
                <td className="px-4 py-2.5 font-medium text-foreground">
                  {row.display_name}
                </td>
                <td className="px-4 py-2.5 text-right">
                  {row.wape !== null ? `${(row.wape * 100).toFixed(2)}%` : "—"}
                </td>
                <td className="px-4 py-2.5 text-right">
                  {row.mae !== null ? formatMoney(row.mae, currency) : "—"}
                </td>
                <td className="px-4 py-2.5 text-right">
                  {row.rmse !== null ? formatMoney(row.rmse, currency) : "—"}
                </td>
                <td className="px-4 py-2.5 text-right">
                  {row.forecast_bias !== null
                    ? formatMoney(row.forecast_bias, currency)
                    : "—"}
                </td>
                <td className="px-4 py-2.5 text-right text-muted">
                  {row.eligible ? row.validation_points : "—"}
                </td>
                <td className="px-4 py-2.5">
                  {row.selected ? (
                    <Badge variant="accent">Selected</Badge>
                  ) : row.eligible ? (
                    <Badge variant="neutral">Evaluated</Badge>
                  ) : (
                    <span className="text-xs text-muted">
                      {row.ineligible_reason ?? "Ineligible"}
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function ForecastWorkspace({
  businessId,
  businessName,
  currency,
  hasProcessedData,
  summaries,
  initialForecast,
}: {
  businessId: string;
  businessName: string;
  currency: string;
  hasProcessedData: boolean;
  summaries: MonthlySummaryRow[];
  initialForecast: ForecastRecord | null;
}) {
  const [forecast, setForecast] = useState<ForecastRecord | null>(
    initialForecast,
  );
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleGenerate() {
    setError(null);
    setRunning(true);
    try {
      const supabase = createClient();
      const { data, error: sessionErr } = await supabase.auth.getSession();
      if (sessionErr || !data.session?.access_token) {
        throw new Error("Session expired. Please sign in again.");
      }
      const next = await generateForecast(
        businessId,
        data.session.access_token,
        90,
      );
      setForecast(next);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not generate forecast.",
      );
    } finally {
      setRunning(false);
    }
  }

  if (!hasProcessedData) {
    return (
      <section className="max-w-2xl rounded-lg border border-line bg-surface p-6 sm:p-8">
        <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
          Financial forecast
        </p>
        <h2 className="mt-3 font-serif text-3xl tracking-tight">
          Process historical records before forecasting
        </h2>
        <p className="mt-4 text-sm leading-7 text-muted">
          Foresight evaluates time-series models strictly on confirmed, processed
          historical data for {businessName}. Upload and process your records
          first to unlock 30, 60, and 90-day projections.
        </p>
        <div className="mt-6">
          <Button asChild>
            <Link href={`/workspace/${businessId}/upload`}>
              Go to data upload
            </Link>
          </Button>
        </div>
      </section>
    );
  }

  return (
    <div className="space-y-10">
      <section className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="text-xs font-medium tracking-[0.18em] text-accent uppercase">
            Forecasting &amp; backtesting
          </p>
          <h2 className="mt-2 font-serif text-3xl tracking-tight sm:text-4xl">
            30, 60, and 90-day financial outlook
          </h2>
          <p className="mt-2 max-w-2xl text-sm text-muted">
            Models are compared via chronological expanding-window backtesting.
            Only models supported by your sample length are evaluated.
          </p>
        </div>
        <Button type="button" disabled={running} onClick={() => void handleGenerate()}>
          <RefreshCw className={`h-4 w-4 ${running ? "animate-spin" : ""}`} />
          {running
            ? "Evaluating models..."
            : forecast
              ? "Recalculate forecast"
              : "Run 30 / 60 / 90-day forecast"}
        </Button>
      </section>

      {error ? (
        <p
          className="rounded-md border border-danger/25 bg-danger/5 px-4 py-3 text-sm text-danger"
          role="alert"
        >
          {error}
        </p>
      ) : null}

      {!forecast ? (
        <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
          <h3 className="font-serif text-2xl tracking-tight">
            Ready to evaluate forecasting models
          </h3>
          <p className="mt-3 max-w-xl text-sm leading-6 text-muted">
            Click &ldquo;Run 30 / 60 / 90-day forecast&rdquo; above to backtest
            eligible models on your {summaries.length} processed month(s) and
            generate revenue, expense, and cash-flow projections.
          </p>
        </section>
      ) : forecast.status === "insufficient_data" ? (
        <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
          <div className="flex items-start gap-3">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-accent" />
            <div>
              <h3 className="font-serif text-2xl tracking-tight">
                Insufficient history for reliable forecasting
              </h3>
              <p className="mt-2 text-sm leading-6 text-muted">
                {forecast.insufficiency_reason}
              </p>
            </div>
          </div>
        </section>
      ) : (
        <>
          <div className="grid gap-4 md:grid-cols-3">
            {(["30", "60", "90"] as const).map((key) => {
              const horizon = forecast.horizon_summaries[key];
              if (!horizon) return null;
              return (
                <div
                  key={key}
                  className="rounded-lg border border-line bg-surface p-6"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-medium tracking-wider text-accent uppercase">
                      Next {horizon.horizon_days} days
                    </span>
                    <Badge
                      variant={
                        horizon.cash_shortage_projected ? "lavender" : "neutral"
                      }
                    >
                      {horizon.cash_shortage_projected
                        ? "Shortage risk"
                        : `${horizon.interval_type} bounds`}
                    </Badge>
                  </div>
                  <p
                    className={`mt-3 font-serif text-3xl tracking-tight ${
                      horizon.projected_net_cash_flow < 0
                        ? "text-danger"
                        : "text-foreground"
                    }`}
                  >
                    {formatMoney(horizon.projected_net_cash_flow, currency)}
                  </p>
                  <p className="mt-1 text-xs text-muted">
                    Projected net cash flow
                  </p>
                  <dl className="mt-4 space-y-1.5 border-t border-line pt-4 text-xs">
                    <div className="flex justify-between">
                      <dt className="text-muted">Projected inflows</dt>
                      <dd className="font-medium text-foreground">
                        {formatMoney(horizon.projected_revenue, currency)}
                      </dd>
                    </div>
                    <div className="flex justify-between">
                      <dt className="text-muted">Projected outflows</dt>
                      <dd className="font-medium text-foreground">
                        {formatMoney(horizon.projected_expenses, currency)}
                      </dd>
                    </div>
                    {horizon.projected_ending_cash_balance !== null ? (
                      <div className="flex justify-between">
                        <dt className="text-muted">Ending cash balance</dt>
                        <dd className="font-medium text-foreground">
                          {formatMoney(
                            horizon.projected_ending_cash_balance,
                            currency,
                          )}
                        </dd>
                      </div>
                    ) : null}
                  </dl>
                </div>
              );
            })}
          </div>

          <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
            <div className="mb-6 flex flex-wrap items-baseline justify-between gap-4">
              <div>
                <h3 className="font-serif text-2xl tracking-tight">
                  Historical vs. projected trajectory
                </h3>
                <p className="mt-1 text-sm text-muted">
                  Granularity:{" "}
                  <span className="font-medium capitalize text-foreground">
                    {forecast.granularity}
                  </span>{" "}
                  · Selected revenue model:{" "}
                  <span className="font-medium text-foreground">
                    {forecast.selected_models.revenue}
                  </span>{" "}
                  · Selected expense model:{" "}
                  <span className="font-medium text-foreground">
                    {forecast.selected_models.expenses}
                  </span>
                </p>
              </div>
              <Badge variant="accent">
                {forecast.observations_used} historical observations
              </Badge>
            </div>

            <ForecastBandChart
              summaries={summaries}
              forecastPoints={forecast.forecast_points}
              currency={currency}
            />
          </section>

          <section className="space-y-6 rounded-lg border border-line bg-surface p-6 sm:p-8">
            <div className="flex items-center gap-2">
              <BarChart3 className="h-5 w-5 text-accent" />
              <h3 className="font-serif text-2xl tracking-tight">
                Chronological backtest comparison
              </h3>
            </div>
            <BacktestTable
              title="Revenue models (out-of-sample)"
              rows={forecast.backtest_metrics.revenue ?? []}
              currency={currency}
            />
            <BacktestTable
              title="Expense models (out-of-sample)"
              rows={forecast.backtest_metrics.expenses ?? []}
              currency={currency}
            />
          </section>

          {forecast.shap_explanations.length > 0 ? (
            <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <div className="flex items-center gap-2">
                <Sparkles className="h-5 w-5 text-accent" />
                <h3 className="font-serif text-2xl tracking-tight">
                  SHAP feature attributions (XGBoost)
                </h3>
              </div>
              <p className="mt-2 text-sm text-muted">
                Top lag, rolling, and calendar features pushing the next-period
                projection up or down.
              </p>
              <div className="mt-5 grid gap-3 sm:grid-cols-2">
                {forecast.shap_explanations.map((item, idx) => (
                  <div
                    key={`${item.target}-${item.feature}-${idx}`}
                    className="flex items-center justify-between gap-4 rounded-md border border-line bg-background/70 px-4 py-3 text-sm"
                  >
                    <div>
                      <p className="font-medium text-foreground">
                        {item.target}:{" "}
                        <span className="font-mono text-xs">{item.feature}</span>
                      </p>
                      <p className="text-xs text-muted">
                        Value: {item.feature_value.toLocaleString()} ·{" "}
                        {item.direction} forecast
                      </p>
                    </div>
                    <span
                      className={`font-mono text-xs font-medium ${
                        item.shap_value >= 0 ? "text-accent" : "text-danger"
                      }`}
                    >
                      {item.shap_value >= 0 ? "+" : ""}
                      {formatMoney(item.shap_value, currency)}
                    </span>
                  </div>
                ))}
              </div>
            </section>
          ) : null}

          {forecast.limitations.length > 0 ? (
            <section className="rounded-lg border border-line bg-surface p-6 sm:p-8">
              <h3 className="font-serif text-xl tracking-tight">
                Forecast assumptions &amp; uncertainty boundaries
              </h3>
              <ul className="mt-4 space-y-2 text-sm leading-6 text-muted">
                {forecast.limitations.map((item) => (
                  <li key={item} className="flex items-start gap-2">
                    <AlertTriangle className="mt-1 h-4 w-4 shrink-0 text-accent" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </section>
          ) : null}
        </>
      )}
    </div>
  );
}
