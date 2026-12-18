"use client";

import { ArrowUpIcon } from "lucide-react";
import { type FormEvent, type ReactNode, useState } from "react";

import { AssistantAvatar } from "@/components/assistants/assistant-avatar";
import { AnswerMarkdown } from "@/components/chat/answer-markdown";
import { readableTextColor } from "@/lib/assistants";
import { isNoAnswer } from "@/lib/citations";
import { cn } from "@/lib/utils";
import type { AssistantAvatar as AvatarName, Citation } from "@/types/api";

/**
 * The pieces of the website chat window, shared by the dashboard preview (M44) and the
 * real embed page (M47), so what admins preview is exactly what visitors get.
 */

export function WidgetHeader({
  name,
  avatar,
  color,
  children,
}: {
  name: string;
  avatar: AvatarName;
  color: string;
  children?: ReactNode; // buttons on the right
}) {
  const onColor = readableTextColor(color);
  return (
    <div className="flex items-center gap-3 px-4 py-3" style={{ backgroundColor: color, color: onColor }}>
      <span
        className="inline-flex rounded-full"
        style={{ boxShadow: `0 0 0 2px ${onColor === "#ffffff" ? "rgb(255 255 255 / 0.35)" : "rgb(0 0 0 / 0.15)"}` }}
      >
        <AssistantAvatar avatar={avatar} color={color} className="size-8" />
      </span>
      <p className="min-w-0 flex-1 truncate font-semibold">{name}</p>
      {children}
    </div>
  );
}

/** A small round button for the coloured header (clear, close). */
export function HeaderButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className="rounded-md p-1 opacity-80 outline-none hover:opacity-100 focus-visible:ring-2 focus-visible:ring-current [&_svg]:size-4"
    >
      {children}
    </button>
  );
}

export function AssistantBubble({ children, muted = false }: { children: ReactNode; muted?: boolean }) {
  return (
    <div
      className={cn(
        "w-fit max-w-[85%] rounded-2xl rounded-bl-md border bg-background px-3 py-2 leading-relaxed",
        muted && "text-muted-foreground",
      )}
    >
      {children}
    </div>
  );
}

export function VisitorBubble({ color, children }: { color: string; children: ReactNode }) {
  return (
    <div className="flex justify-end">
      <p
        className="max-w-[85%] rounded-2xl rounded-br-md px-3 py-2 leading-relaxed break-words whitespace-pre-wrap"
        style={{ backgroundColor: color, color: readableTextColor(color) }}
      >
        {children}
      </p>
    </div>
  );
}

export function TypingDots() {
  return (
    <AssistantBubble muted>
      <span className="inline-flex gap-1" role="status" aria-label="Answering">
        {[0, 1, 2].map((dot) => (
          <span
            key={dot}
            className="size-1.5 animate-pulse rounded-full bg-current"
            style={{ animationDelay: `${dot * 150}ms` }}
          />
        ))}
      </span>
    </AssistantBubble>
  );
}

/** An answer with its [n] markers and the list of sources it cites. */
export function AnswerBubble({
  text,
  citations,
  streaming = false,
  footer,
}: {
  text: string;
  citations: Citation[];
  streaming?: boolean;
  /** Under the bubble: 👍 / 👎 on the real widget (M49), nothing in the preview. */
  footer?: ReactNode;
}) {
  const [openSource, setOpenSource] = useState<number | null>(null);
  const numbers = citations.map((citation) => citation.number);

  return (
    <div>
      <div className="w-fit max-w-[85%] rounded-2xl rounded-bl-md border bg-background px-3 py-2">
        {!streaming && isNoAnswer(text) ? (
          <p className="leading-relaxed text-muted-foreground">{text}</p>
        ) : (
          <AnswerMarkdown
            text={text}
            streaming={streaming}
            citedNumbers={numbers}
            openSource={openSource}
            onCite={(number) => setOpenSource((open) => (open === number ? null : number))}
          />
        )}
        {citations.length > 0 && (
          <ul className="mt-2 flex flex-wrap gap-1.5 border-t pt-2 text-xs" aria-label="Sources">
            {citations.map((citation) => (
              <li
                key={citation.number}
                className={cn(
                  "rounded-md px-1.5 py-0.5 text-muted-foreground",
                  openSource === citation.number ? "bg-evidence/10 text-evidence" : "bg-muted",
                )}
                title={citation.snippet}
              >
                {citation.number}. {citation.document_title}
                {citation.page_number !== null && `, p. ${citation.page_number}`}
              </li>
            ))}
          </ul>
        )}
      </div>
    {footer && <div className="mt-1 flex flex-wrap items-center">{footer}</div>}
    </div>
  );
}

/** The rounded message box with a send button in the brand colour. */
export function WidgetComposer({
  color,
  disabled,
  placeholder,
  onSend,
}: {
  color: string;
  disabled: boolean;
  placeholder: string;
  onSend: (question: string) => void;
}) {
  const [question, setQuestion] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    const text = question.trim();
    if (!text || disabled) return;
    onSend(text);
    setQuestion("");
  }

  return (
    <form onSubmit={submit}>
      <div className="flex items-center gap-2 rounded-full border bg-background px-3 py-1 focus-within:ring-3 focus-within:ring-ring/50">
        <input
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          placeholder={placeholder}
          aria-label={placeholder}
          maxLength={2000}
          className="h-8 min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-muted-foreground"
        />
        <button
          type="submit"
          disabled={!question.trim() || disabled}
          aria-label="Send"
          className="inline-flex size-7 shrink-0 items-center justify-center rounded-full outline-none transition-opacity disabled:opacity-40 focus-visible:ring-2 focus-visible:ring-ring"
          style={{ backgroundColor: color, color: readableTextColor(color) }}
        >
          <ArrowUpIcon className="size-4" />
        </button>
      </div>
    </form>
  );
}
