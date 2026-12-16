"use client";

import { FileTextIcon } from "lucide-react";
import Link from "next/link";
import { Button } from "react-aria-components";

/** A new chat: say what the assistant can do and offer questions about the user's own files. */
export function ChatEmptyState({
  documentTitles,
  onAsk,
}: {
  documentTitles: string[]; // ready documents
  onAsk: (question: string) => void;
}) {
  const suggestions = documentTitles.slice(0, 3).map((title) => `What is “${title}” about?`);

  return (
    <div className="mx-auto flex w-full max-w-xl flex-1 flex-col justify-center py-12">
      <h1 className="text-2xl font-semibold tracking-tight">Ask your knowledge base</h1>
      <p className="mt-2 text-[0.9375rem] leading-relaxed text-muted-foreground">
        Test the assistant your customers will talk to. It answers only from your documents and
        shows the exact passages it used, so you can check every answer.
      </p>

      {suggestions.length > 0 ? (
        <ul className="mt-8 grid gap-2">
          {suggestions.map((question) => (
            <li key={question}>
              <Button
                onPress={() => onAsk(question)}
                className="flex w-full cursor-pointer items-center gap-3 rounded-xl border px-4 py-3 text-left text-sm outline-none transition-colors hover:bg-muted/60 focus-visible:ring-3 focus-visible:ring-ring/40"
              >
                <FileTextIcon className="size-4 shrink-0 text-evidence" aria-hidden />
                <span className="truncate">{question}</span>
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-8 rounded-xl border border-dashed px-4 py-3 text-sm text-muted-foreground">
          Your knowledge base has no ready documents yet.{" "}
          <Link href="/knowledge-base" className="font-medium text-foreground hover:underline">
            Upload a file or add a web page
          </Link>{" "}
          first, then come back to test the answers.
        </p>
      )}
    </div>
  );
}
