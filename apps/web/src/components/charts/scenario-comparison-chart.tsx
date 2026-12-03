"use client";

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ScenarioComparisonPoint } from "@/lib/intelligence/types";

export function ScenarioComparisonChart({
  points,
  currency,
  mode = "net_cash_flow",
}: {
  points: ScenarioComparisonPoint[];
  currency: string;
  mode?: "net_cash_flow" | "cash_balance";
}) {
  if (points.length === 0) return null;

  const data = points.map((p) => ({
    label: p.period_label,
    baseline:
      mode === "cash_balance" ? p.baseline_cash_balance : p.baseline_net_cash_flow,
    simulated:
      mode === "cash_balance" ? p.simulated_cash_balance : p.simulated_net_cash_flow,
  }));

  return (
    <div
      className="h-72 w-full"
      role="img"
      aria-label="Baseline versus simulated cash projection"
    >
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 10, right: 14, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="#e3ddd3" strokeDasharray="3 3" vertical={false} />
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
              const formatted = new Intl.NumberFormat("en-US", {
                style: "currency",
                currency,
                maximumFractionDigits: 0,
              }).format(Number(value ?? 0));
              return [
                formatted,
                name === "baseline" ? "Baseline forecast" : "Simulated scenario",
              ];
            }}
          />
          <Line
            type="monotone"
            dataKey="baseline"
            stroke="#5c6578"
            strokeWidth={2}
            strokeDasharray="5 4"
            dot={false}
          />
          <Line
            type="monotone"
            dataKey="simulated"
            stroke="#141c2b"
            strokeWidth={2.25}
            dot={{ r: 2.5, fill: "#141c2b" }}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
