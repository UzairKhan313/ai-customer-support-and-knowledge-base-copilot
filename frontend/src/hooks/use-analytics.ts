import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { api, orgHeaders } from "@/lib/api";
import { type AnalyticsFilters, periodParams } from "@/lib/analytics";
import type {
  AnalyticsOverview,
  ConversationDetail,
  ConversationSummary,
  DayCount,
  Page,
  UnansweredQuestion,
  UnansweredReason,
} from "@/types/api";

const keys = {
  all: (orgId: string) => ["orgs", orgId, "analytics"] as const,
};

function get<T>(orgId: string, path: string, params: URLSearchParams) {
  return api.get<T>(`/analytics/${path}?${params}`, { headers: orgHeaders(orgId) });
}

export function useOverview(orgId: string, filters: AnalyticsFilters) {
  return useQuery({
    queryKey: [...keys.all(orgId), "overview", filters],
    queryFn: () => get<AnalyticsOverview>(orgId, "overview", periodParams(filters)),
    placeholderData: keepPreviousData, // switching the range doesn't blank the page
  });
}

export function useTimeseries(orgId: string, filters: AnalyticsFilters) {
  return useQuery({
    queryKey: [...keys.all(orgId), "timeseries", filters],
    queryFn: () => get<DayCount[]>(orgId, "timeseries", periodParams(filters)),
    placeholderData: keepPreviousData,
  });
}

export const UNANSWERED_PAGE_SIZE = 10;

export function useUnanswered(
  orgId: string,
  filters: AnalyticsFilters,
  reason: UnansweredReason | null,
  page: number,
) {
  return useQuery({
    queryKey: [...keys.all(orgId), "unanswered", filters, reason, page],
    queryFn: () => {
      const params = periodParams(filters);
      params.set("limit", String(UNANSWERED_PAGE_SIZE));
      params.set("offset", String(page * UNANSWERED_PAGE_SIZE));
      if (reason) params.set("reason", reason);
      return get<Page<UnansweredQuestion>>(orgId, "unanswered", params);
    },
    placeholderData: keepPreviousData,
  });
}

export const CONVERSATIONS_PAGE_SIZE = 20;

/** Website conversations (M52 browser). */
export function useBrowseConversations(orgId: string, unansweredOnly: boolean, page: number) {
  return useQuery({
    queryKey: [...keys.all(orgId), "conversations", unansweredOnly, page],
    queryFn: () => {
      const params = new URLSearchParams({
        limit: String(CONVERSATIONS_PAGE_SIZE),
        offset: String(page * CONVERSATIONS_PAGE_SIZE),
      });
      if (unansweredOnly) params.set("unanswered_only", "true");
      return get<Page<ConversationSummary>>(orgId, "conversations", params);
    },
    placeholderData: keepPreviousData,
  });
}

export function useBrowseConversation(orgId: string, conversationId: string) {
  return useQuery({
    queryKey: [...keys.all(orgId), "conversations", "detail", conversationId],
    queryFn: () =>
      api.get<ConversationDetail>(`/analytics/conversations/${conversationId}`, {
        headers: orgHeaders(orgId),
      }),
  });
}
