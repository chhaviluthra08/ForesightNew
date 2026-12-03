"use client";

import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { MonthlySummaryRow } from "@/lib/processing/types";

function formatShortMonth(iso: string): string {
  const [y, m] = iso.slice(0, 7).split("-").map(Number);
  const date = new Date(Date.UTC(y, m - 1, 1));
  return date.toLocaleDateString("en-US", {
    month: "short",
    year: "2-digit",
    timeZone: "UTC",
  });
}

export function CashflowTrendChart({
  summaries,
  currency,
}: {
  summaries: MonthlySummaryRow[];
  currency: string;
}) {
  if (summaries.length === 0) return null;

  const data = summaries.map((row) => ({
    month: formatShortMonth(row.period_month),
    revenue: Number(row.total_revenue),
    expenses: Number(row.total_expenses),
    netCashFlow: Number(row.net_cash_flow),
  }));

  return (
    <div className="h-72 w-full" role="img" aria-label="Monthly revenue, expenses, and net cash flow">
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 10, right: 12, left: 0, bottom: 0 }}>
          <CartesianGrid stroke="#e3ddd3" strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="month"
            tickLine={false}
            axisLine={false}
            fontSize={12}
            stroke="#5c6578"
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
              const num = Number(value ?? 0);
              const labelMap: Record<string, string> = {
                revenue: "Revenue / Inflow",
                expenses: "Expenses / Outflow",
                netCashFlow: "Net cash flow",
              };
              const formatted = new Intl.NumberFormat("en-US", {
                style: "currency",
                currency,
                maximumFractionDigits: 0,
              }).format(num);
              return [formatted, labelMap[String(name)] ?? String(name)];
            }}
          />
          <Bar dataKey="revenue" fill="#3c5e86" radius={[4, 4, 0, 0]} maxBarSize={28} />
          <Bar dataKey="expenses" fill="#c7b9d9" radius={[4, 4, 0, 0]} maxBarSize={28} />
          <Line
            type="monotone"
            dataKey="netCashFlow"
            stroke="#141c2b"
            strokeWidth={2}
            dot={{ r: 3, fill: "#141c2b" }}
          />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
