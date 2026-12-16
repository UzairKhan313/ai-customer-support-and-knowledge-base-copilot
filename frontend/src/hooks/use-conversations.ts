import { useQuery } from "@tanstack/react-query";

import { api, orgHeaders } from "@/lib/api";
import type { ChatMessage, Conversation } from "@/types/api";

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
  });
}
