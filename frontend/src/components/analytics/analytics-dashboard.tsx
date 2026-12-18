"use client";

import { type ReactNode, useMemo, useState, useSyncExternalStore } from "react";

import { QuestionsChart } from "@/components/analytics/questions-chart";
import { ReasonBadge } from "@/components/analytics/reason-badge";
import { UnansweredTable } from "@/components/analytics/unanswered-table";
import { PageHeader } from "@/components/dashboard/page-header";
import { useCurrentOrg } from "@/components/org/org-provider";
import { NativeSelect } from "@/components/shared/native-select";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useOverview, useTimeseries } from "@/hooks/use-analytics";
import {
  type AnalyticsFilters,
  CHANNELS,
  type ChannelFilter,
  percent,
  RANGES,
  type RangeDays,
  viewerTimeZone,
} from "@/lib/analytics";
import { cn } from "@/lib/utils";
import type { AnalyticsOverview, UnansweredReason } from "@/types/api";

const neverChanges = () => () => {};

/** M52: how the assistant is used, how often it can't answer, and how people rate it. */
export function AnalyticsDashboard() {
  const { currentOrg } = useCurrentOrg();
  const [days, setDays] = useState<RangeDays>(30);
  const [channel, setChannel] = useState<ChannelFilter>("all");
  // The browser's time zone (none while rendering on the server)
  const tz = useSyncExternalStore(neverChanges, viewerTimeZone, () => null);
  const filters = useMemo<AnalyticsFilters | null>(
    () => (tz ? { days, channel, tz } : null),
    [days, channel, tz],
  );

  return (
    <>
      <PageHeader title="Analytics" description="How your assistant is used, and where it falls short.">
        <div className="flex flex-wrap items-center gap-2">
          <ChannelSwitch value={channel} onChange={setChannel} />
          <NativeSelect
            aria-label="Period"
            value={days}
            onChange={(event) => setDays(Number(event.target.value) as RangeDays)}
          >
            {RANGES.map((range) => (
              <option key={range.days} value={range.days}>
                {range.label}
              </option>
            ))}
          </NativeSelect>
        </div>
      </PageHeader>
      {filters && <AnalyticsBody orgId={currentOrg.id} filters={filters} />}
    </>
  );
}

function AnalyticsBody({ orgId, filters }: { orgId: string; filters: AnalyticsFilters }) {
  const overview = useOverview(orgId, filters);
  const timeseries = useTimeseries(orgId, filters);

  return (
    <div className="grid gap-6">
      {overview.isError ? (
        <p className="text-sm text-destructive">Could not load the numbers. Refresh to try again.</p>
      ) : (
        <KpiCards overview={overview.data} />
      )}

      <Card>
        <CardHeader>
          <CardTitle>Questions per day</CardTitle>
          <CardDescription>
            Each bar is all the questions asked that day; the top part is the ones that went unanswered.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {timeseries.isError && <p className="text-sm text-destructive">Could not load the chart.</p>}
          {timeseries.isPending && <div className="h-64 animate-pulse rounded-lg bg-muted/50" />}
          {timeseries.data && <QuestionsChart days={timeseries.data} />}
        </CardContent>
      </Card>

      <UnansweredTable orgId={orgId} filters={filters} />
    </div>
  );
}

function KpiCards({ overview }: { overview: AnalyticsOverview | undefined }) {
  const o = overview;
  const rated = o ? o.ratings.up + o.ratings.down : 0;
  return (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4" aria-busy={!o}>
      <Kpi
        label="Questions"
        value={o ? o.questions.toLocaleString() : null}
        detail={o && `in ${o.conversations.toLocaleString()} conversation${o.conversations === 1 ? "" : "s"}`}
      />
      <Kpi
        label="Unanswered"
        value={o ? percent(o.unanswered_rate) : null}
        detail={
          o &&
          (o.answers ? `${o.unanswered} of ${o.answers} answers` : "No answers in this period")
        }
      >
        {o && o.unanswered > 0 && (
          <ul className="mt-3 flex flex-wrap gap-1.5">
            {(Object.entries(o.unanswered_by_reason) as [UnansweredReason, number][])
              .filter(([, count]) => count > 0)
              .map(([reason, count]) => (
                <li key={reason} className="inline-flex items-center gap-1 text-xs">
                  <ReasonBadge reason={reason} />
                  <span className="tabular-nums text-muted-foreground">{count}</span>
                </li>
              ))}
          </ul>
        )}
      </Kpi>
      <Kpi
        label="Helpful"
        value={o ? percent(o.positive_rate) : null}
        detail={
          o &&
          (rated
            ? `${o.ratings.up} 👍 · ${o.ratings.down} 👎 (${percent(o.feedback_rate)} of answers rated)`
            : "No ratings yet")
        }
      />
      <Kpi
        label="Answer time"
        value={o ? (o.avg_answer_ms === null ? "—" : `${(o.avg_answer_ms / 1000).toFixed(1)} s`) : null}
        detail={o && "Average, from question to full answer"}
      />
    </div>
  );
}

function Kpi({
  label,
  value,
  detail,
  children,
}: {
  label: string;
  value: string | null; // null while loading
  detail: string | null | undefined | false;
  children?: ReactNode;
}) {
  return (
    <Card size="sm">
      <CardContent>
        <p className="text-sm text-muted-foreground">{label}</p>
        {value === null ? (
          <div className="mt-1 h-9 w-20 animate-pulse rounded-md bg-muted" />
        ) : (
          <p className="mt-1 text-3xl font-semibold tracking-tight tabular-nums">{value}</p>
        )}
        {detail && <p className="mt-1 text-xs text-muted-foreground">{detail}</p>}
        {children}
      </CardContent>
    </Card>
  );
}

function ChannelSwitch({
  value,
  onChange,
}: {
  value: ChannelFilter;
  onChange: (channel: ChannelFilter) => void;
}) {
  return (
    <div className="inline-flex rounded-lg border p-0.5" role="group" aria-label="Chats">
      {CHANNELS.map((channel) => (
        <button
          key={channel.value}
          type="button"
          aria-pressed={value === channel.value}
          onClick={() => onChange(channel.value)}
          className={cn(
            "rounded-md px-2.5 py-1 text-xs font-medium text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
            value === channel.value && "bg-muted text-foreground",
          )}
        >
          {channel.label}
        </button>
      ))}
    </div>
  );
}
