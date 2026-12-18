import type { ConversationChannel, UnansweredReason } from "@/types/api";

/** The viewer's time zone: "per day" means THEIR days, not UTC's (M51 `tz`). */
export function viewerTimeZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

export const RANGES = [
  { days: 7, label: "Last 7 days" },
  { days: 30, label: "Last 30 days" },
  { days: 90, label: "Last 90 days" },
] as const;
export type RangeDays = (typeof RANGES)[number]["days"];

export type ChannelFilter = ConversationChannel | "all";
export const CHANNELS: { value: ChannelFilter; label: string }[] = [
  { value: "all", label: "All chats" },
  { value: "widget", label: "Website" },
  { value: "dashboard", label: "Dashboard" },
];

export type AnalyticsFilters = { days: RangeDays; channel: ChannelFilter; tz: string };

/** Query string for the M51 endpoints: the server works out the dates in `tz`. */
export function periodParams({ days, channel, tz }: AnalyticsFilters): URLSearchParams {
  const end = new Date();
  const start = new Date(end);
  start.setDate(end.getDate() - (days - 1));
  const params = new URLSearchParams({ start: localDay(start), end: localDay(end), tz });
  if (channel !== "all") params.set("channel", channel);
  return params;
}

function localDay(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

export const REASONS: Record<UnansweredReason, { label: string; description: string }> = {
  no_answer: {
    label: "Didn't know",
    description: "The assistant said the documents don't cover it.",
  },
  low_confidence: {
    label: "Weak sources",
    description: "It answered, but even its best source matched the question poorly.",
  },
  thumbs_down: {
    label: "Rated 👎",
    description: "The person said the answer wasn't helpful.",
  },
};

export function percent(share: number | null): string {
  return share === null ? "—" : `${Math.round(share * 100)}%`;
}

export function formatDay(day: string, style: "short" | "long" = "short"): string {
  // "2026-12-03" is a calendar day: format it as such, not as UTC midnight
  const [year, month, date] = day.split("-").map(Number);
  return new Date(year, month - 1, date).toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    ...(style === "long" ? { weekday: "short", year: "numeric" } : {}),
  });
}

export function formatWhen(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  });
}
