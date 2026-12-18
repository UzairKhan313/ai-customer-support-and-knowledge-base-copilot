import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError } from "@/lib/api";
import { readSSE } from "@/lib/sse";
import { type WidgetAuth, visitorStorage, widgetGet, widgetSend, widgetStream } from "@/lib/widget-api";
import type { ChatStreamEvent, Citation, Feedback, FeedbackChoice } from "@/types/api";

export type WidgetChatMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  status: "done" | "streaming" | "error";
  /** False until the server has saved the answer (only saved answers can be rated, M49). */
  saved: boolean;
  feedback: Feedback | null;
};

type StoredMessage = {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations: Citation[];
  feedback: Feedback | null;
};

/**
 * A visitor's conversation in the website widget (M47): restores it after a page reload,
 * sends questions to the public API (M46) and streams the answers in.
 */
export function useWidgetChat(assistantId: string, auth: WidgetAuth | null, visitorId: string | null) {
  const storageKey = `support-copilot:conversation:${assistantId}`;
  const [messages, setMessages] = useState<WidgetChatMessage[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null); // e.g. "Too many messages…"
  const abortRef = useRef<AbortController | null>(null);

  // A reload continues the visitor's conversation (if this browser remembers it)
  useEffect(() => {
    if (!auth || !visitorId) return;
    const saved = visitorStorage.get(storageKey);
    if (!saved) return;
    let cancelled = false;
    widgetGet<StoredMessage[]>(
      `/conversations/${saved}/messages?visitor_id=${encodeURIComponent(visitorId)}`,
      auth,
    )
      .then((history) => {
        if (cancelled) return;
        setConversationId(saved);
        setMessages(history.map((message) => ({ ...message, status: "done", saved: true })));
      })
      .catch(() => visitorStorage.remove(storageKey)); // gone or not theirs: start fresh
    return () => {
      cancelled = true;
    };
  }, [auth, visitorId, storageKey]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const send = useCallback(
    async (question: string) => {
      if (!auth || !visitorId || sending) return;
      const controller = new AbortController();
      abortRef.current = controller;
      const answerId = `answer-${Date.now()}`;
      setNotice(null);
      setSending(true);
      setMessages((current) => [
        ...current,
        {
          id: `question-${Date.now()}`,
          role: "user",
          content: question,
          citations: [],
          status: "done",
          saved: false,
          feedback: null,
        },
        {
          id: answerId,
          role: "assistant",
          content: "",
          citations: [],
          status: "streaming",
          saved: false,
          feedback: null,
        },
      ]);
      const updateAnswer = (patch: (message: WidgetChatMessage) => Partial<WidgetChatMessage>) =>
        setMessages((current) =>
          current.map((message) => (message.id === answerId ? { ...message, ...patch(message) } : message)),
        );

      let response: Response;
      try {
        response = await widgetStream(
          "/chat/stream",
          { question, visitor_id: visitorId, conversation_id: conversationId },
          auth,
          controller.signal,
        );
      } catch (error) {
        setSending(false);
        if (controller.signal.aborted) return;
        // Refused before anything was saved (e.g. too many messages): take the exchange back
        setMessages((current) => current.slice(0, -2));
        setNotice(
          error instanceof ApiError && error.status === 429
            ? error.message
            : "Your message couldn't be sent. Please try again.",
        );
        return;
      }

      let finished = false;
      try {
        await readSSE(response, ({ event, data }) => {
          const streamEvent = { event, data } as ChatStreamEvent;
          if (streamEvent.event === "start") {
            setConversationId(streamEvent.data.conversation_id);
            visitorStorage.set(storageKey, streamEvent.data.conversation_id);
          } else if (streamEvent.event === "token") {
            updateAnswer((message) => ({ content: message.content + streamEvent.data.text }));
          } else if (streamEvent.event === "citations") {
            updateAnswer(() => ({ citations: streamEvent.data }));
          } else if (streamEvent.event === "done") {
            finished = true;
            // The real id from the server: needed to rate the answer (M49)
            updateAnswer(() => ({
              id: streamEvent.data.message_id,
              content: streamEvent.data.content,
              status: "done",
              saved: true,
            }));
          } else if (streamEvent.event === "error") {
            finished = true;
            updateAnswer(() => ({ content: streamEvent.data.message, status: "error" }));
          }
        });
      } catch {
        // connection lost mid-answer: handled just below
      }
      if (!finished && !controller.signal.aborted) {
        updateAnswer(() => ({ status: "error", content: "The answer was cut off. Please ask again." }));
      }
      setSending(false);
    },
    [auth, visitorId, sending, conversationId, storageKey],
  );

  const reset = useCallback(() => {
    abortRef.current?.abort();
    visitorStorage.remove(storageKey);
    setConversationId(null);
    setMessages([]);
    setNotice(null);
    setSending(false);
  }, [storageKey]);

  /** M49: 👍 / 👎 on a saved answer (null takes it back). Throws if it couldn't be saved. */
  const rate = useCallback(
    async (messageId: string, choice: FeedbackChoice) => {
      if (!auth || !visitorId || !conversationId) throw new Error("Not ready");
      const path = `/conversations/${conversationId}/messages/${messageId}/feedback`;
      const feedback =
        choice === null
          ? await widgetSend<Feedback>("DELETE", `${path}?visitor_id=${encodeURIComponent(visitorId)}`, auth)
          : await widgetSend<Feedback>("PUT", path, auth, { ...choice, visitor_id: visitorId });
      setMessages((current) =>
        current.map((message) => (message.id === messageId ? { ...message, feedback } : message)),
      );
    },
    [auth, visitorId, conversationId],
  );

  return { messages, sending, notice, send, reset, rate };
}
