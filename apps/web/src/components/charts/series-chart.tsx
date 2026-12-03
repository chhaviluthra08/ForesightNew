"use client";

import {
  Area,
  AreaChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export type ChartPoint = {
  label: string;
  value: number;
};

/**
 * Draws a series that the caller already calculated.
 * An empty series renders nothing, so the chart cannot invent a trend.
 */
export function SeriesChart({
  points,
  label,
}: {
  points: ChartPoint[];
  label: string;
}) {
  if (points.length === 0) return null;

  return (
    <div className="h-56 w-full" role="img" aria-label={label}>
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={points} margin={{ top: 8, right: 8, left: 0, bottom: 0 }}>
          <XAxis dataKey="label" tickLine={false} axisLine={false} fontSize={12} />
          <YAxis tickLine={false} axisLine={false} fontSize={12} width={48} />
          <Tooltip />
          <Area
            type="monotone"
            dataKey="value"
            stroke="#3c5e86"
            fill="#d5e2f2"
            strokeWidth={1.5}
          />
        </AreaChart>
      </ResponsiveContainer>
    </div>
  );
}
