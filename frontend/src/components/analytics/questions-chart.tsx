"use client";

import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { formatDay } from "@/lib/analytics";
import type { DayCount } from "@/types/api";

const SERIES = [
  { key: "answered", label: "Answered", color: "var(--viz-answered)" },
  { key: "unanswered", label: "Unanswered", color: "var(--viz-unanswered)" },
] as const;

type Row = DayCount & { answered: number };

/** Questions per day, split into answered / unanswered (stacked: the bar's height = all questions). */
export function QuestionsChart({ days }: { days: DayCount[] }) {
  const [showTable, setShowTable] = useState(false);
  const rows: Row[] = days.map((day) => ({
    ...day,
    answered: Math.max(day.questions - day.unanswered, 0),
  }));
  const empty = rows.every((row) => row.questions === 0);

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
        {SERIES.map((series) => (
          <span key={series.key} className="inline-flex items-center gap-1.5">
            <span className="size-2.5 rounded-sm" style={{ backgroundColor: series.color }} aria-hidden />
            {series.label}
          </span>
        ))}
        <button
          type="button"
          onClick={() => setShowTable((shown) => !shown)}
          className="ml-auto rounded-md px-1.5 py-0.5 underline-offset-4 outline-none hover:text-foreground hover:underline focus-visible:ring-3 focus-visible:ring-ring/50"
          aria-expanded={showTable}
        >
          {showTable ? "Show chart" : "Show as table"}
        </button>
      </div>

      {showTable ? (
        <DaysTable rows={rows} />
      ) : (
        <div className="relative h-64" role="img" aria-label={summary(rows)}>
          {empty && (
            <p className="absolute inset-0 z-10 flex items-center justify-center text-sm text-muted-foreground">
              No questions in this period.
            </p>
          )}
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={rows} margin={{ top: 4, right: 4, bottom: 0, left: -16 }} barCategoryGap="20%">
              <CartesianGrid vertical={false} stroke="var(--border)" />
              <XAxis
                dataKey="day"
                tickFormatter={(day: string) => formatDay(day)}
                tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                tickLine={false}
                axisLine={{ stroke: "var(--border)" }}
                minTickGap={16}
              />
              <YAxis
                allowDecimals={false}
                tick={{ fontSize: 11, fill: "var(--muted-foreground)" }}
                tickLine={false}
                axisLine={false}
              />
              <Tooltip cursor={{ fill: "var(--muted)" }} content={<DayTooltip />} />
              {SERIES.map((series, index) => (
                <Bar
                  key={series.key}
                  dataKey={series.key}
                  name={series.label}
                  stackId="questions"
                  fill={series.color}
                  // The card colour around each segment = the 2px gap between them
                  stroke="var(--card)"
                  strokeWidth={2}
                  radius={index === SERIES.length - 1 ? [4, 4, 0, 0] : 0}
                  maxBarSize={36}
                  isAnimationActive={false}
                />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  );
}

function summary(rows: Row[]): string {
  const questions = rows.reduce((sum, row) => sum + row.questions, 0);
  const unanswered = rows.reduce((sum, row) => sum + row.unanswered, 0);
  return `Questions per day: ${questions} questions in ${rows.length} days, ${unanswered} unanswered.`;
}

type TooltipProps = { active?: boolean; payload?: { payload: Row }[] };

function DayTooltip({ active, payload }: TooltipProps) {
  const row = payload?.[0]?.payload;
  if (!active || !row) return null;
  return (
    <div className="rounded-lg border bg-popover px-3 py-2 text-xs text-popover-foreground shadow-md">
      <p className="mb-1.5 font-medium">{formatDay(row.day, "long")}</p>
      <p className="mb-1 flex justify-between gap-6">
        <span className="text-muted-foreground">Questions</span>
        <strong className="tabular-nums">{row.questions}</strong>
      </p>
      {[...SERIES].reverse().map((series) => (
        <p key={series.key} className="flex items-center justify-between gap-6">
          <span className="inline-flex items-center gap-1.5 text-muted-foreground">
            <span className="h-0.5 w-3 rounded-full" style={{ backgroundColor: series.color }} aria-hidden />
            {series.label}
          </span>
          <strong className="tabular-nums">{row[series.key]}</strong>
        </p>
      ))}
    </div>
  );
}

function DaysTable({ rows }: { rows: Row[] }) {
  return (
    <div className="max-h-64 overflow-y-auto">
      <table className="w-full text-sm">
        <thead className="sticky top-0 bg-card">
          <tr className="border-b text-left text-xs text-muted-foreground">
            <th className="py-2 pr-4 font-medium">Day</th>
            <th className="py-2 pr-4 text-right font-medium">Questions</th>
            <th className="py-2 pr-4 text-right font-medium">Answered</th>
            <th className="py-2 text-right font-medium">Unanswered</th>
          </tr>
        </thead>
        <tbody className="divide-y">
          {[...rows].reverse().map((row) => (
            <tr key={row.day}>
              <td className="py-1.5 pr-4">{formatDay(row.day, "long")}</td>
              <td className="py-1.5 pr-4 text-right tabular-nums">{row.questions}</td>
              <td className="py-1.5 pr-4 text-right tabular-nums">{row.answered}</td>
              <td className="py-1.5 text-right tabular-nums">{row.unanswered}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
