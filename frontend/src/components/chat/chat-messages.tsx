"use client";

import {
  AlertCircleIcon,
  CheckIcon,
  CopyIcon,
  RotateCwIcon,
  ScanSearchIcon,
  SearchXIcon,
  SparklesIcon,
  TriangleAlertIcon,
} from "lucide-react";
import Link from "next/link";
import { type ReactNode, useId, useState } from "react";

import { AnswerMarkdown } from "@/components/chat/answer-markdown";
import { SourceList } from "@/components/chat/source-list";
import { Button } from "@/components/ui/button";
import { isNoAnswer } from "@/lib/citations";
import type { Citation } from "@/types/api";

export function UserMessage({ text }: { text: string }) {
  return (
    <div className="flex justify-end">
      <p className="max-w-[80%] rounded-2xl bg-muted px-4 py-2.5 text-[0.9375rem] leading-relaxed whitespace-pre-wrap">
        {text}
      </p>
    </div>
  );
}

type AssistantMessageProps = {
  text: string;
  citations: Citation[];
  status?: "done" | "streaming" | "error" | "stopped";
  meta?: string | null; // e.g. "Answered in 0.6 s"
  error?: string | null;
  onRetry?: () => void;
  /** The retrieval trace (M42), shown under the answer when "Retrieval" is pressed. */
  debug?: ReactNode;
  /** 👍 / 👎 (M49), for saved answers only. */
  feedback?: ReactNode;
  /** M57: the hallucination check flagged this answer; these claims aren't in the sources. */
  unsupportedClaims?: string[] | null;
};

export function AssistantMessage({
  text,
  citations,
  status = "done",
  meta,
  error,
  onRetry,
  debug,
  feedback,
  unsupportedClaims,
}: AssistantMessageProps) {
  const idPrefix = useId();
  const [openSource, setOpenSource] = useState<number | null>(null);
  const [debugOpen, setDebugOpen] = useState(false);
  const streaming = status === "streaming";

  // Pressing a marker in the text opens that source and brings its row into view
  function toggleSource(number: number, scroll: boolean) {
    setOpenSource((current) => (current === number ? null : number));
    if (scroll) {
      requestAnimationFrame(() =>
        document
          .getElementById(`${idPrefix}-source-${number}-row`)
          ?.scrollIntoView({ block: "nearest", behavior: "smooth" }),
      );
    }
  }

  return (
    <article className="flex gap-3" aria-busy={streaming}>
      <div className="mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-md bg-foreground text-background">
        <SparklesIcon className="size-3.5" aria-hidden />
      </div>
      <div className="min-w-0 flex-1">
        <p className="mb-1 text-sm font-medium">Copilot</p>

        {!text && streaming && <SearchingIndicator />}

        {text && !streaming && isNoAnswer(text) ? (
          <NoAnswer />
        ) : (
          text && (
            <AnswerMarkdown
              text={text}
              streaming={streaming}
              citedNumbers={citations.map((citation) => citation.number)}
              openSource={openSource}
              onCite={(number) => toggleSource(number, true)}
            />
          )
        )}

        {unsupportedClaims && !streaming && <UnsupportedWarning claims={unsupportedClaims} />}

        {status === "error" && (
          <div role="alert" className="mt-2 flex flex-wrap items-center gap-3 rounded-lg border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
            <AlertCircleIcon className="size-4 shrink-0" aria-hidden />
            <span className="flex-1">{error ?? "Something went wrong while answering."}</span>
            {onRetry && (
              <Button variant="outline" size="sm" onPress={onRetry}>
                <RotateCwIcon /> Retry
              </Button>
            )}
          </div>
        )}
        {status === "stopped" && (
          <p className="mt-2 text-sm text-muted-foreground">You stopped this answer, so it wasn&apos;t saved.</p>
        )}

        {citations.length > 0 && !streaming && (
          <SourceList
            citations={citations}
            openSource={openSource}
            onToggle={(number) => toggleSource(number, false)}
            idPrefix={idPrefix}
          />
        )}

        {status === "done" && text && (
          <div className="mt-2 flex flex-wrap items-center gap-1 text-xs text-muted-foreground">
            <CopyButton text={text} />
            {debug && (
              <Button
                variant="ghost"
                size="xs"
                onPress={() => setDebugOpen((open) => !open)}
                aria-expanded={debugOpen}
                className="text-muted-foreground"
              >
                <ScanSearchIcon /> Retrieval
              </Button>
            )}
            {meta && <span className="ml-2">{meta}</span>}
            {/* Last: its comment form opens on a line of its own, below these buttons */}
            {feedback && <span className="ml-2 h-4 w-px bg-border" aria-hidden />}
            {feedback}
          </div>
        )}
        {debugOpen && debug}
      </div>
    </article>
  );
}

/** M57: shown to the team (never to website visitors) when an answer may be made up. */
function UnsupportedWarning({ claims }: { claims: string[] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="mt-3 rounded-lg border border-amber-500/40 bg-amber-500/5 px-3 py-2 text-sm">
      <p className="flex items-start gap-2">
        <TriangleAlertIcon className="mt-0.5 size-4 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />
        <span className="flex-1">
          <span className="font-medium">Possibly not backed by your documents.</span>{" "}
          <span className="text-muted-foreground">
            A check after answering found {claims.length === 1 ? "a claim" : "claims"} the sources don&apos;t
            support.
          </span>
        </span>
        {claims.length > 0 && (
          <Button variant="ghost" size="xs" onPress={() => setOpen((o) => !o)} aria-expanded={open}>
            {open ? "Hide" : `Show ${claims.length === 1 ? "claim" : `${claims.length} claims`}`}
          </Button>
        )}
      </p>
      {open && (
        <ul className="mt-2 ml-6 list-disc space-y-1 text-muted-foreground">
          {claims.map((claim, index) => (
            <li key={index}>{claim}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

function SearchingIndicator() {
  return (
    <p className="flex items-center gap-2 text-sm text-muted-foreground">
      <span className="flex gap-1" aria-hidden>
        <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground/70 [animation-delay:-0.3s]" />
        <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground/70 [animation-delay:-0.15s]" />
        <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground/70" />
      </span>
      Searching your documents
    </p>
  );
}

function NoAnswer() {
  return (
    <div className="flex items-start gap-3 rounded-lg border border-dashed px-3 py-3 text-sm">
      <SearchXIcon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
      <div>
        <p className="font-medium">Not covered by your documents</p>
        <p className="mt-0.5 text-muted-foreground">
          The assistant only answers from your knowledge base, so it didn&apos;t guess.{" "}
          <Link href="/knowledge-base" className="font-medium text-foreground underline-offset-2 hover:underline">
            Add a document
          </Link>{" "}
          that covers this topic.
        </p>
      </div>
    </div>
  );
}

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      // Copy the readable answer, without the [n] markers
      await navigator.clipboard.writeText(text.replace(/\s?\[\d+(?:\s*,\s*\d+)*\]/g, ""));
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard blocked (permissions): nothing to do
    }
  }

  return (
    <Button
      variant="ghost"
      size="xs"
      onPress={copy}
      aria-label={copied ? "Copied" : "Copy answer"}
      className="-ml-2 text-muted-foreground"
    >
      {copied ? <CheckIcon /> : <CopyIcon />}
      {copied ? "Copied" : "Copy"}
    </Button>
  );
}
