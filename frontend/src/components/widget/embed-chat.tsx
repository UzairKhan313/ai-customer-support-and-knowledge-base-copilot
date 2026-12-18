"use client";

import { useQuery } from "@tanstack/react-query";
import { RotateCcwIcon, XIcon } from "lucide-react";
import { useEffect, useMemo, useRef, useSyncExternalStore } from "react";

import { FeedbackButtons } from "@/components/chat/feedback-buttons";
import {
  AnswerBubble,
  AssistantBubble,
  HeaderButton,
  TypingDots,
  VisitorBubble,
  WidgetComposer,
  WidgetHeader,
} from "@/components/widget/widget-parts";
import { useWidgetChat } from "@/hooks/use-widget-chat";
import { ApiError } from "@/lib/api";
import { detectEmbedParent, getVisitorId, type WidgetAuth, widgetGet } from "@/lib/widget-api";
import type { WidgetConfig } from "@/types/api";

/** Message the widget script (M48) listens for, to close the chat panel. */
export const CLOSE_MESSAGE = "support-copilot:close";

type BrowserInfo = { parent: string | null; visitorId: string };
let browserInfo: BrowserInfo | null = null;

/** Read once in the browser; while Next.js renders on the server there's none (null). */
function getBrowserInfo(): BrowserInfo {
  browserInfo ??= { parent: detectEmbedParent(), visitorId: getVisitorId() };
  return browserInfo;
}
const neverChanges = () => () => {};

/**
 * M47: the chat window a website visitor sees. It runs inside the iframe that widget.js
 * (M48) adds to the company's website, and talks to the public API (M46) with the
 * assistant's public key. No login, no cookies.
 */
export function EmbedChat({ assistantId, widgetKey }: { assistantId: string; widgetKey: string }) {
  const browser = useSyncExternalStore(neverChanges, getBrowserInfo, () => null);

  const auth = useMemo<WidgetAuth | null>(
    () => (browser && widgetKey ? { widgetKey, parent: browser.parent } : null),
    [browser, widgetKey],
  );
  const config = useQuery({
    queryKey: ["widget", widgetKey, browser?.parent],
    queryFn: () => widgetGet<WidgetConfig>("/assistant", auth!),
    enabled: auth !== null,
    retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
    staleTime: Infinity,
  });

  if (!widgetKey) {
    return <Unavailable>This chat isn&apos;t set up correctly: the widget key is missing.</Unavailable>;
  }
  if (config.isError) {
    const status = config.error instanceof ApiError ? config.error.status : 0;
    return (
      <Unavailable>
        {status === 403
          ? "This chat isn't available on this website."
          : status === 401
            ? "This chat isn't set up correctly. The website owner needs to update it."
            : "The chat couldn't load. Please try again later."}
      </Unavailable>
    );
  }
  if (!config.data || !browser || !auth) {
    return <div className="h-dvh bg-background" aria-busy="true" />;
  }
  if (config.data.id !== assistantId) {
    return <Unavailable>This chat isn&apos;t set up correctly: the key belongs to another assistant.</Unavailable>;
  }
  return <ChatWindow config={config.data} auth={auth} visitorId={browser.visitorId} />;
}

function ChatWindow({
  config,
  auth,
  visitorId,
}: {
  config: WidgetConfig;
  auth: WidgetAuth;
  visitorId: string;
}) {
  const chat = useWidgetChat(config.id, auth, visitorId);
  const framed = auth.parent !== null;
  const bottomRef = useRef<HTMLDivElement>(null);
  const lastMessage = chat.messages.at(-1);

  // Follow the conversation as answers stream in
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ block: "end" });
  }, [chat.messages.length, lastMessage?.content]);

  function close() {
    // targetOrigin: only the page we're framed on may read it (when we know it)
    const target = auth.parent && auth.parent !== "unknown" ? auth.parent : "*";
    window.parent.postMessage({ type: CLOSE_MESSAGE }, target);
  }

  // Focus is inside this frame while the visitor chats, so Escape is pressed HERE,
  // not on the website: pass it on to widget.js
  useEffect(() => {
    if (!framed) return;
    const target = auth.parent && auth.parent !== "unknown" ? auth.parent : "*";
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") window.parent.postMessage({ type: CLOSE_MESSAGE }, target);
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [framed, auth.parent]);

  return (
    <div className="flex h-dvh flex-col bg-background text-sm">
      <WidgetHeader name={config.name} avatar={config.avatar} color={config.theme_color}>
        {chat.messages.length > 0 && (
          <HeaderButton label="Start a new conversation" onClick={chat.reset}>
            <RotateCcwIcon />
          </HeaderButton>
        )}
        {framed && (
          <HeaderButton label="Close chat" onClick={close}>
            <XIcon />
          </HeaderButton>
        )}
      </WidgetHeader>

      <main className="flex-1 space-y-3 overflow-y-auto bg-muted/30 px-4 py-4" aria-live="polite">
        <AssistantBubble>{config.welcome_message}</AssistantBubble>
        {chat.messages.map((message) =>
          message.role === "user" ? (
            <VisitorBubble key={message.id} color={config.theme_color}>
              {message.content}
            </VisitorBubble>
          ) : message.status === "streaming" && !message.content ? (
            <TypingDots key={message.id} />
          ) : message.status === "error" ? (
            <AssistantBubble key={message.id} muted>
              {message.content}
            </AssistantBubble>
          ) : (
            <AnswerBubble
              key={message.id}
              text={message.content}
              citations={message.citations}
              streaming={message.status === "streaming"}
              footer={
                message.saved && message.status === "done" ? (
                  <FeedbackButtons
                    feedback={message.feedback}
                    onChange={(choice) => chat.rate(message.id, choice)}
                  />
                ) : undefined
              }
            />
          ),
        )}
        <div ref={bottomRef} />
      </main>

      <footer className="border-t bg-background p-3">
        {chat.notice && (
          <p className="mb-2 px-1 text-xs text-destructive" role="alert">
            {chat.notice}
          </p>
        )}
        <WidgetComposer
          color={config.theme_color}
          disabled={chat.sending}
          placeholder="Type your question"
          onSend={(question) => void chat.send(question)}
        />
        <p className="mt-2 text-center text-[0.7rem] text-muted-foreground">
          AI answers from {config.name}&apos;s help documents. They can be wrong.
        </p>
      </footer>
    </div>
  );
}

function Unavailable({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex h-dvh items-center justify-center bg-background p-6 text-center text-sm text-muted-foreground">
      <p role="alert">{children}</p>
    </div>
  );
}
