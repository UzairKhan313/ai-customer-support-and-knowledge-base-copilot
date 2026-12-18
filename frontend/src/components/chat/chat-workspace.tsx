"use client";

import { useCallback, useState } from "react";

import { ChatView } from "@/components/chat/chat-view";
import { FeedbackButtons } from "@/components/chat/feedback-buttons";
import { RetrievalDebug } from "@/components/chat/retrieval-trace";
import { useCurrentOrg } from "@/components/org/org-provider";
import { useChatStream } from "@/hooks/use-chat-stream";
import { useConversations, useMessages, useRateAnswer } from "@/hooks/use-conversations";
import { useDocuments } from "@/hooks/use-documents";
import { ApiError } from "@/lib/api";

/** Data + streaming for the chat page. What it looks like lives in ChatView. */
export function ChatWorkspace({ initialConversationId }: { initialConversationId: string | null }) {
  const { currentOrg } = useCurrentOrg();
  const [conversationId, setConversationId] = useState(initialConversationId);
  const conversations = useConversations(currentOrg.id);
  const history = useMessages(currentOrg.id, conversationId);
  const documents = useDocuments(currentOrg.id);
  const rateAnswer = useRateAnswer(currentOrg.id, conversationId);

  const handleConversation = useCallback((id: string) => {
    setConversationId(id);
    // Update the URL (/chat → /chat/<id>) WITHOUT navigating: navigating would remount this
    // component and cut the stream that's still arriving
    if (window.location.pathname !== `/chat/${id}`) {
      window.history.replaceState(null, "", `/chat/${id}`);
    }
  }, []);
  const { pending, send, stop, isStreaming } = useChatStream(currentOrg.id, handleConversation);

  // The pending question is also in the saved history after "start": show it only once
  const messages = (history.data ?? []).filter((m) => m.id !== pending?.userMessageId);
  const notFound = history.error instanceof ApiError && history.error.status === 404;
  const active = conversations.data?.find((conversation) => conversation.id === conversationId);

  return (
    <ChatView
      conversations={conversations.data}
      conversationsLoading={conversations.isPending}
      conversationsError={conversations.isError}
      activeId={conversationId}
      title={active?.title ?? (conversationId ? "Conversation" : "New chat")}
      messages={messages}
      historyState={
        conversationId === null ? "idle" : notFound ? "not-found" : history.isPending ? "loading" : "ready"
      }
      pending={pending}
      isStreaming={isStreaming}
      documentTitles={(documents.data ?? []).filter((d) => d.status === "ready").map((d) => d.title)}
      onSend={(question) => void send(question, conversationId)}
      onStop={stop}
      renderDebug={
        conversationId
          ? (messageId) => (
              <RetrievalDebug orgId={currentOrg.id} conversationId={conversationId} messageId={messageId} />
            )
          : undefined
      }
      renderFeedback={(message) => (
        <FeedbackButtons
          feedback={message.feedback}
          onChange={async (choice) => {
            await rateAnswer.mutateAsync({ messageId: message.id, choice });
          }}
        />
      )}
    />
  );
}
