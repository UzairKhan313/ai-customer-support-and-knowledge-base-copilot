import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, orgHeaders } from "@/lib/api";
import { isBeingChecked } from "@/lib/citations";
import type { ChatMessage, Conversation, Feedback, FeedbackChoice } from "@/types/api";

export const conversationKeys = {
  all: (orgId: string) => ["orgs", orgId, "conversations"] as const,
  messages: (orgId: string, conversationId: string) =>
    ["orgs", orgId, "conversations", conversationId, "messages"] as const,
};

export function useConversations(orgId: string) {
  return useQuery({
    queryKey: conversationKeys.all(orgId),
    queryFn: () =>
      api.get<Conversation[]>("/conversations?limit=50", { headers: orgHeaders(orgId) }),
  });
}

export function useMessages(orgId: string, conversationId: string | null) {
  return useQuery({
    queryKey: conversationKeys.messages(orgId, conversationId ?? "new"),
    queryFn: () =>
      api.get<ChatMessage[]>(`/conversations/${conversationId}/messages`, {
        headers: orgHeaders(orgId),
      }),
    enabled: conversationId !== null, // a new chat has no history to load
    // M57: the worker checks each new answer a few seconds after it's given; poll until done
    refetchInterval: (query) => (query.state.data?.some((m) => isBeingChecked(m)) ? 3000 : false),
  });
}

/** M49: rate an answer of this conversation (null takes the rating back). */
export function useRateAnswer(orgId: string, conversationId: string | null) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async ({ messageId, choice }: { messageId: string; choice: FeedbackChoice }) => {
      const url = `/conversations/${conversationId}/messages/${messageId}/feedback`;
      const headers = orgHeaders(orgId);
      if (choice === null) {
        await api.delete(url, { headers });
        return null;
      }
      return api.put<Feedback>(url, choice, { headers });
    },
    // Keep the saved rating in the cached history (it's shown again when you come back)
    onSuccess: (feedback, { messageId }) => {
      if (!conversationId) return;
      queryClient.setQueryData<ChatMessage[]>(conversationKeys.messages(orgId, conversationId), (old) =>
        old?.map((message) => (message.id === messageId ? { ...message, feedback } : message)),
      );
    },
  });
}
