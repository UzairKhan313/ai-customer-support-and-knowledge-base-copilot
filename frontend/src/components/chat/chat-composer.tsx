"use client";

import { ArrowUpIcon, SquareIcon } from "lucide-react";
import { type FormEvent, type KeyboardEvent, useLayoutEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";

const MAX_LENGTH = 2000; // same limit as the backend's ChatRequest
const MAX_HEIGHT = 200; // px, then the textarea scrolls

export function ChatComposer({
  onSend,
  onStop,
  isStreaming,
}: {
  onSend: (question: string) => void;
  onStop: () => void;
  isStreaming: boolean;
}) {
  const [value, setValue] = useState("");
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const question = value.trim();

  // Grow with the text, up to MAX_HEIGHT
  useLayoutEffect(() => {
    const textarea = textareaRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, MAX_HEIGHT)}px`;
  }, [value]);

  function submit(event?: FormEvent) {
    event?.preventDefault();
    if (!question || isStreaming) return;
    onSend(question);
    setValue("");
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends, Shift+Enter adds a new line (IME composition must not send)
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) submit(event);
  }

  return (
    <form onSubmit={submit}>
      <div className="flex items-end gap-2 rounded-2xl border bg-background p-2 pl-4 shadow-xs transition-[border-color,box-shadow] focus-within:border-ring focus-within:ring-3 focus-within:ring-ring/30">
        <textarea
          ref={textareaRef}
          aria-label="Your question"
          placeholder="Ask about your documents…"
          rows={1}
          maxLength={MAX_LENGTH}
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={handleKeyDown}
          className="flex-1 resize-none self-center bg-transparent py-1.5 text-[0.9375rem] leading-relaxed outline-none placeholder:text-muted-foreground"
        />
        {isStreaming ? (
          <Button
            variant="outline"
            size="icon"
            className="rounded-full"
            aria-label="Stop answering"
            onPress={onStop}
          >
            <SquareIcon className="fill-current" />
          </Button>
        ) : (
          <Button
            type="submit"
            size="icon"
            className="rounded-full"
            aria-label="Send"
            isDisabled={!question}
          >
            <ArrowUpIcon />
          </Button>
        )}
      </div>
      <p className="mt-2 text-center text-xs text-muted-foreground">
        Answers come only from your knowledge base. Press Enter to send, Shift + Enter for a new
        line.
      </p>
    </form>
  );
}
