import { useQuery } from "@tanstack/react-query";

import { api, ApiError, orgHeaders } from "@/lib/api";
import type { RetrievalLog } from "@/types/api";

/** The retrieval trace of one answer. Fetched only when the Debug panel opens (M42). */
export function useRetrievalLog(orgId: string, conversationId: string, messageId: string) {
  return useQuery({
    queryKey: ["orgs", orgId, "conversations", conversationId, "retrieval", messageId],
    queryFn: () =>
      api.get<RetrievalLog>(
        `/conversations/${conversationId}/messages/${messageId}/retrieval`,
        { headers: orgHeaders(orgId) },
      ),
    staleTime: Infinity, // a log never changes once written
    // 404 = this answer has no log (given before M42): asking again won't change that
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });
}
