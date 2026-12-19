"use client";

import { ArrowLeftIcon, ThumbsDownIcon, ThumbsUpIcon } from "lucide-react";
import Link from "next/link";

import { ReasonBadge } from "@/components/analytics/reason-badge";
import { AssistantMessage, UserMessage } from "@/components/chat/chat-messages";
import { useCurrentOrg } from "@/components/org/org-provider";
import { useBrowseConversation } from "@/hooks/use-analytics";
import { ApiError } from "@/lib/api";
import { formatWhen } from "@/lib/analytics";
import { flaggedClaims } from "@/lib/citations";
import type { ChatMessage } from "@/types/api";

/** M52: one website conversation, read-only, with what was flagged and how it was rated. */
export function ConversationTranscript({ conversationId }: { conversationId: string }) {
  const { currentOrg } = useCurrentOrg();
  const { data, isPending, error } = useBrowseConversation(currentOrg.id, conversationId);

  const backLink = (
    <Link
      href="/conversations"
      className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
    >
      <ArrowLeftIcon className="size-4" />
      Conversations
    </Link>
  );

  if (isPending) return <p className="text-sm text-muted-foreground">Loading conversation…</p>;
  if (error || !data) {
    const notFound = error instanceof ApiError && error.status === 404;
    return (
      <div>
        {backLink}
        <p className="text-sm text-destructive">
          {notFound ? "This conversation doesn't exist in this workspace." : "Could not load it."}
        </p>
      </div>
    );
  }

  const { conversation, messages } = data;
  return (
    <div className="max-w-3xl">
      {backLink}
      <h1 className="text-2xl font-bold tracking-tight">{conversation.title}</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Website visitor
        {conversation.assistant_name && ` · answered by ${conversation.assistant_name}`}
        {" · "}started <time dateTime={conversation.created_at}>{formatWhen(conversation.created_at)}</time>
        {conversation.unanswered > 0 && ` · ${conversation.unanswered} unanswered`}
        {conversation.unsupported > 0 && ` · ${conversation.unsupported} possibly unsupported`}
      </p>

      <div className="mt-8 grid gap-8">
        {messages.map((message) =>
          message.role === "user" ? (
            <UserMessage key={message.id} text={message.content} />
          ) : (
            <AssistantMessage
              key={message.id}
              text={message.content}
              citations={message.citations}
              meta={formatWhen(message.created_at)}
              unsupportedClaims={flaggedClaims(message)}
              feedback={
                message.feedback || message.unanswered_reason ? <AnswerReview message={message} /> : undefined
              }
            />
          ),
        )}
      </div>
    </div>
  );
}

/** What the visitor thought of the answer, and whether it was flagged (M49 + M50). */
function AnswerReview({ message }: { message: ChatMessage }) {
  const rating = message.feedback?.rating;
  return (
    <>
      {rating && (
        <span className="inline-flex items-center gap-1">
          {rating === "up" ? (
            <ThumbsUpIcon className="size-3.5" aria-hidden />
          ) : (
            <ThumbsDownIcon className="size-3.5" aria-hidden />
          )}
          {rating === "up" ? "Visitor found it helpful" : "Visitor found it unhelpful"}
        </span>
      )}
      {message.unanswered_reason && <ReasonBadge reason={message.unanswered_reason} />}
      {message.feedback?.comment && (
        <p className="basis-full border-l-2 pl-2 text-xs text-foreground">
          <span className="text-muted-foreground">Their comment: </span>
          {message.feedback.comment}
        </p>
      )}
    </>
  );
}
