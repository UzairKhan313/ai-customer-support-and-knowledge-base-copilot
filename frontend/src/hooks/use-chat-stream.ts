import { useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";

import { conversationKeys } from "@/hooks/use-conversations";
import { ApiError, apiStream, orgHeaders } from "@/lib/api";
import { readSSE } from "@/lib/sse";
import type { ChatMessage, ChatStreamEvent, Citation } from "@/types/api";

/** The exchange in progress: shown below the saved history until it's saved too. */
export type PendingExchange = {
  question: string;
  userMessageId: string | null; // known after the "start" event
  answer: string; // grows token by token
  citations: Citation[];
  status: "streaming" | "error" | "stopped";
  error: string | null;
};

export function useChatStream(orgId: string, onConversation: (id: string) => void) {
  const queryClient = useQueryClient();
  const [pending, setPending] = useState<PendingExchange | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  // Leaving the page stops the stream (the question stays saved on the server)
  useEffect(() => () => abortRef.current?.abort(), []);

  const send = useCallback(
    async (question: string, conversationId: string | null) => {
      const controller = new AbortController();
      abortRef.current = controller;
      setPending({
        question,
        userMessageId: null,
        answer: "",
        citations: [],
        status: "streaming",
        error: null,
      });

      let activeId = conversationId;
      let userMessageId: string | null = null;
      let citations: Citation[] = [];
      let finished = false; // got "done" or "error"
      const fail = (status: "error" | "stopped", error: string | null) => {
        setPending((current) => current && { ...current, status, error });
        // The question was saved before the answer started: reload it from the server
        if (activeId) {
          void queryClient.invalidateQueries({
            queryKey: conversationKeys.messages(orgId, activeId),
          });
        }
        void queryClient.invalidateQueries({ queryKey: conversationKeys.all(orgId) });
      };

      try {
        const response = await apiStream(
          "/chat/stream",
          { question, conversation_id: conversationId },
          { headers: orgHeaders(orgId), signal: controller.signal },
        );
        await readSSE(response, (raw) => {
          const message = raw as ChatStreamEvent;
          switch (message.event) {
            case "start":
              activeId = message.data.conversation_id;
              userMessageId = message.data.user_message_id;
              setPending((current) => current && { ...current, userMessageId });
              onConversation(activeId);
              break;
            case "token":
              setPending(
                (current) => current && { ...current, answer: current.answer + message.data.text },
              );
              break;
            case "citations":
              citations = message.data;
              setPending((current) => current && { ...current, citations });
              break;
            case "done": {
              if (!activeId || !userMessageId) break;
              const now = new Date().toISOString();
              const saved: ChatMessage[] = [
                {
                  id: userMessageId,
                  role: "user",
                  content: question,
                  citations: [],
                  provider: null,
                  model: null,
                  latency_ms: null,
                  created_at: now,
                },
                {
                  id: message.data.message_id,
                  role: "assistant",
                  content: message.data.content, // cleaned by the server
                  citations,
                  provider: message.data.provider,
                  model: message.data.model,
                  latency_ms: message.data.latency_ms,
                  created_at: now,
                },
              ];
              // Move the exchange into the history cache (no refetch, no flicker)…
              queryClient.setQueryData<ChatMessage[]>(
                conversationKeys.messages(orgId, activeId),
                (old = []) => [...old.filter((m) => !saved.some((s) => s.id === m.id)), ...saved],
              );
              setPending(null); // …and stop showing it as "pending" (same render)
              finished = true;
              void queryClient.invalidateQueries({ queryKey: conversationKeys.all(orgId) });
              break;
            }
            case "error":
              finished = true;
              fail("error", message.data.message);
              break;
          }
        });
        // The connection closed without "done" or "error" (server restarted, network…)
        if (!finished) fail("error", "The answer was interrupted, please try again");
      } catch (error) {
        if (controller.signal.aborted) fail("stopped", null);
        else {
          fail(
            "error",
            error instanceof ApiError ? error.message : "Connection lost, please try again",
          );
        }
      } finally {
        if (abortRef.current === controller) abortRef.current = null;
      }
    },
    [orgId, onConversation, queryClient],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  return { pending, send, stop, isStreaming: pending?.status === "streaming" };
}
