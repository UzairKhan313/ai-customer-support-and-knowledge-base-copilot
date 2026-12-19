"use client";

import { SquarePenIcon } from "lucide-react";
import { type ReactNode, useEffect, useRef } from "react";

import { AssistantMessage, UserMessage } from "@/components/chat/chat-messages";
import { ChatComposer } from "@/components/chat/chat-composer";
import { ChatEmptyState } from "@/components/chat/chat-empty-state";
import { ConversationRail } from "@/components/chat/conversation-rail";
import { LinkButton } from "@/components/ui/button";
import { flaggedClaims } from "@/lib/citations";
import type { PendingExchange } from "@/hooks/use-chat-stream";
import type { ChatMessage, Conversation } from "@/types/api";

function answerMeta(message: ChatMessage): string | null {
  if (message.latency_ms === null) return null;
  return `Answered in ${(message.latency_ms / 1000).toFixed(1)} s`;
}

export type ChatViewProps = {
  conversations: Conversation[] | undefined;
  conversationsLoading: boolean;
  conversationsError: boolean;
  activeId: string | null;
  title: string;
  messages: ChatMessage[];
  historyState: "idle" | "loading" | "not-found" | "ready";
  pending: PendingExchange | null;
  isStreaming: boolean;
  documentTitles: string[];
  onSend: (question: string) => void;
  onStop: () => void;
  /** The retrieval trace of a saved answer (M42 Debug panel). */
  renderDebug?: (messageId: string) => ReactNode;
  /** 👍 / 👎 under a saved answer (M49). */
  renderFeedback?: (message: ChatMessage) => ReactNode;
};

/** Everything on screen, from props only (the data lives in ChatWorkspace). */
export function ChatView(props: ChatViewProps) {
  const { messages, pending } = props;
  const isEmpty = props.activeId === null && !pending;

  // Keep the newest text in view while it streams in
  const bottomRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [messages.length, pending?.answer, pending?.status]);

  return (
    <div className="flex h-dvh min-h-0">
      <aside className="hidden w-64 shrink-0 border-r lg:block">
        <ConversationRail
          conversations={props.conversations}
          activeId={props.activeId}
          isLoading={props.conversationsLoading}
          isError={props.conversationsError}
        />
      </aside>

      <section className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between gap-4 border-b px-6">
          <h1 className="truncate text-sm font-medium">{props.title}</h1>
          <LinkButton href="/chat" variant="ghost" size="sm" className="lg:hidden">
            <SquarePenIcon /> New chat
          </LinkButton>
        </header>

        <div className="min-h-0 flex-1 overflow-y-auto">
          <div className="mx-auto flex min-h-full w-full max-w-3xl flex-col px-6 pt-8">
            {props.historyState === "not-found" && (
              <p className="text-sm text-destructive">
                This conversation doesn&apos;t exist in this workspace.
              </p>
            )}
            {props.historyState === "loading" && !pending && (
              <p className="text-sm text-muted-foreground">Loading conversation…</p>
            )}
            {isEmpty && <ChatEmptyState documentTitles={props.documentTitles} onAsk={props.onSend} />}

            <div className="grid gap-8 pb-8">
              {messages.map((message) =>
                message.role === "user" ? (
                  <UserMessage key={message.id} text={message.content} />
                ) : (
                  <AssistantMessage
                    key={message.id}
                    text={message.content}
                    citations={message.citations}
                    meta={answerMeta(message)}
                    debug={props.renderDebug?.(message.id)}
                    feedback={props.renderFeedback?.(message)}
                    unsupportedClaims={flaggedClaims(message)}
                  />
                ),
              )}
              {pending && (
                <>
                  <UserMessage text={pending.question} />
                  <AssistantMessage
                    text={pending.answer}
                    citations={pending.citations}
                    status={pending.status}
                    error={pending.error}
                    onRetry={() => props.onSend(pending.question)}
                  />
                </>
              )}
            </div>
            <div ref={bottomRef} />
          </div>
        </div>

        <div className="shrink-0 bg-background px-6 pt-2 pb-4">
          <div className="mx-auto max-w-3xl">
            <ChatComposer onSend={props.onSend} onStop={props.onStop} isStreaming={props.isStreaming} />
          </div>
        </div>
      </section>
    </div>
  );
}
