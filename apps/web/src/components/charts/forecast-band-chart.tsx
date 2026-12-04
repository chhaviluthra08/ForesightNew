"use client";

import { useState } from "react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Button } from "@/components/ui/button";
import type { ForecastPoint } from "@/lib/intelligence/types";
import type { MonthlySummaryRow } from "@/lib/processing/types";

type MetricKey = "net_cash_flow" | "revenue" | "expenses" | "cash_balance";

function formatShortMonth(iso: string): string {
  const [y, m] = iso.slice(0, 7).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, 1)).toLocaleDateString("en-US", {
    month: "short",
    year: "2-digit",
    timeZone: "UTC",
  });
}

export function ForecastBandChart({
  summaries,
  forecastPoints,
  currency,
}: {
  summaries: MonthlySummaryRow[];
  forecastPoints: ForecastPoint[];
  currency: string;
}) {
  const hasBalance = forecastPoints.some((p) => p.cash_balance !== null);
  const allConformal =
    forecastPoints.length > 0 &&
    forecastPoints.every((p) => p.interval_type === "conformal");
  const bandLabel = allConformal
    ? "Conformal 90% band"
    : "Heuristic uncertainty range";
  const [metric, setMetric] = useState<MetricKey>("net_cash_flow");

  if (forecastPoints.length === 0) return null;

  const historicalSlice = summaries.slice(-12).map((row) => {
    const val =
      metric === "revenue"
        ? Number(row.total_revenue)
        : metric === "expenses"
          ? Number(row.total_expenses)
          : metric === "cash_balance"
            ? row.closing_cash_balance !== null
              ? Number(row.closing_cash_balance)
              : null
            : Number(row.net_cash_flow);
    return {
      label: formatShortMonth(row.period_month),
      historical: val,
      projected: null as number | null,
      band: null as [number, number] | null,
    };
  });

  // Bridge last historical point onto projected line for visual continuity
  const lastHist = historicalSlice[historicalSlice.length - 1];
  const boundaryLabel = lastHist?.label;

  const projectedSlice = forecastPoints.map((pt) => {
    const val =
      metric === "revenue"
        ? pt.revenue
        : metric === "expenses"
          ? pt.expenses
          : metric === "cash_balance"
            ? pt.cash_balance
            : pt.net_cash_flow;
    const low =
      metric === "revenue"
        ? pt.revenue_lower
        : metric === "expenses"
          ? pt.expenses_lower
          : metric === "cash_balance"
            ? pt.cash_balance_lower
            : pt.net_cash_flow_lower;
    const high =
      metric === "revenue"
        ? pt.revenue_upper
        : metric === "expenses"
          ? pt.expenses_upper
          : metric === "cash_balance"
            ? pt.cash_balance_upper
            : pt.net_cash_flow_upper;

    return {
      label: pt.period_label,
      historical: null as number | null,
      projected: val,
      band:
        low !== null && high !== null
          ? ([Math.min(low, high), Math.max(low, high)] as [number, number])
          : null,
    };
  });

  if (lastHist && lastHist.historical !== null && projectedSlice.length > 0) {
    lastHist.projected = lastHist.historical;
  }

  const chartData = [...historicalSlice, ...projectedSlice];

  const tabs: { key: MetricKey; label: string; enabled: boolean }[] = [
    { key: "net_cash_flow", label: "Net cash flow", enabled: true },
    { key: "revenue", label: "Revenue", enabled: true },
    { key: "expenses", label: "Expenses", enabled: true },
    { key: "cash_balance", label: "Cash balance", enabled: hasBalance },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        {tabs
          .filter((t) => t.enabled)
          .map((t) => (
            <Button
              key={t.key}
              type="button"
              variant={metric === t.key ? "primary" : "secondary"}
              onClick={() => setMetric(t.key)}
            >
              {t.label}
            </Button>
          ))}
      </div>

      <div
        className="h-80 w-full"
        role="img"
        aria-label="Historical and projected financial series with uncertainty interval"
      >
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart
            data={chartData}
            margin={{ top: 12, right: 16, left: 0, bottom: 0 }}
          >
            <CartesianGrid
              stroke="#e3ddd3"
              strokeDasharray="3 3"
              vertical={false}
            />
            <XAxis
              dataKey="label"
              tickLine={false}
              axisLine={false}
              fontSize={12}
              stroke="#5c6578"
              minTickGap={16}
            />
            <YAxis
              tickLine={false}
              axisLine={false}
              fontSize={12}
              width={64}
              stroke="#5c6578"
              tickFormatter={(v: number) =>
                new Intl.NumberFormat("en-US", {
                  notation: "compact",
                  maximumFractionDigits: 1,
                }).format(v)
              }
            />
            <Tooltip
              contentStyle={{
                backgroundColor: "#fbf9f6",
                borderColor: "#e3ddd3",
                borderRadius: "8px",
                fontSize: "12px",
              }}
              formatter={(value: unknown, name: unknown) => {
                if (Array.isArray(value)) {
                  const fmt = (n: number) =>
                    new Intl.NumberFormat("en-US", {
                      style: "currency",
                      currency,
                      maximumFractionDigits: 0,
                    }).format(n);
                  return [
                    `${fmt(Number(value[0]))} – ${fmt(Number(value[1]))}`,
                    bandLabel,
                  ];
                }
                const formatted = new Intl.NumberFormat("en-US", {
                  style: "currency",
                  currency,
                  maximumFractionDigits: 0,
                }).format(Number(value ?? 0));
                return [
                  formatted,
                  name === "historical" ? "Historical" : "Projected",
                ];
              }}
            />
            {boundaryLabel ? (
              <ReferenceLine
                x={boundaryLabel}
                stroke="#e3ddd3"
                strokeDasharray="4 4"
              />
            ) : null}
            <Area
              type="monotone"
              dataKey="band"
              stroke="none"
              fill="#d5e2f2"
              fillOpacity={0.75}
              isAnimationActive={false}
            />
            <Line
              type="monotone"
              dataKey="historical"
              stroke="#141c2b"
              strokeWidth={2}
              dot={{ r: 2.5, fill: "#141c2b" }}
              connectNulls={false}
            />
            <Line
              type="monotone"
              dataKey="projected"
              stroke="#3c5e86"
              strokeWidth={2}
              strokeDasharray="5 4"
              dot={{ r: 2.5, fill: "#3c5e86" }}
              connectNulls={false}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
