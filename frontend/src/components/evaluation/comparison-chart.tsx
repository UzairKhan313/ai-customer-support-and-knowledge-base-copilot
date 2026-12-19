"use client";

import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatScore, setupColor } from "@/lib/evaluation";
import type { SetupKey } from "@/types/api";

export type ComparisonRow = { metric: string } & Partial<Record<SetupKey, number | null>>;

/** Grouped bars: one group per score, one bar per setup (same colour as everywhere else). */
export function ComparisonChart({
  rows,
  setups,
}: {
  rows: ComparisonRow[];
  setups: { key: SetupKey; label: string }[];
}) {
  return (
    <div className="h-64" role="img" aria-label="Scores of each setup, compared. The same numbers are in the table.">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: -20 }} barCategoryGap="22%">
          <CartesianGrid vertical={false} stroke="var(--border)" />
          <XAxis
            dataKey="metric"
            tick={{ fontSize: 12, fill: "var(--muted-foreground)" }}
            tickLine={false}
            axisLine={{ stroke: "var(--border)" }}
          />
          <YAxis
            domain={[0, 1]}
            ticks={[0, 0.25, 0.5, 0.75, 1]}
            tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
            tickLine={false}
            axisLine={false}
          />
          <Tooltip cursor={{ fill: "var(--muted)" }} content={<ScoreTooltip setups={setups} />} />
          {setups.map((setup) => (
            <Bar
              key={setup.key}
              dataKey={setup.key}
              name={setup.label}
              fill={setupColor(setup.key)}
              stroke="var(--card)"
              strokeWidth={2}
              radius={[4, 4, 0, 0]}
              maxBarSize={40}
              isAnimationActive={false}
            />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

type TooltipProps = {
  active?: boolean;
  payload?: { payload: ComparisonRow }[];
  setups: { key: SetupKey; label: string }[];
};

function ScoreTooltip({ active, payload, setups }: TooltipProps) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded-lg border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <p className="mb-1.5 font-medium">{row.metric}</p>
      {setups.map((setup) => (
        <p key={setup.key} className="flex items-center justify-between gap-6">
          <span className="inline-flex items-center gap-1.5 text-muted-foreground">
            <span className="size-2.5 rounded-sm" style={{ backgroundColor: setupColor(setup.key) }} aria-hidden />
            {setup.label}
          </span>
          <strong className="tabular-nums">{formatScore(row[setup.key])}</strong>
        </p>
      ))}
    </div>
  );
}
