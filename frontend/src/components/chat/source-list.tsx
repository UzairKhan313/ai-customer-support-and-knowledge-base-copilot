"use client";

import { ChevronDownIcon, FileTextIcon } from "lucide-react";
import Link from "next/link";
import { Button } from "react-aria-components";

import { cn } from "@/lib/utils";
import type { Citation } from "@/types/api";

/** The answer's receipts: every cited passage, expandable to the exact text that was used. */
export function SourceList({
  citations,
  openSource,
  onToggle,
  idPrefix,
}: {
  citations: Citation[];
  openSource: number | null;
  onToggle: (number: number) => void;
  idPrefix: string;
}) {
  return (
    <div className="mt-4">
      <p className="mb-1.5 text-xs font-medium text-muted-foreground">
        {citations.length === 1 ? "1 source" : `${citations.length} sources`}
      </p>
      <ol className="divide-y overflow-hidden rounded-lg border">
        {citations.map((citation) => {
          const open = openSource === citation.number;
          const panelId = `${idPrefix}-source-${citation.number}`;
          return (
            <li key={citation.number} id={`${panelId}-row`} className={cn(open && "bg-evidence/[0.04]")}>
              <Button
                onPress={() => onToggle(citation.number)}
                aria-expanded={open}
                aria-controls={panelId}
                className="flex w-full cursor-pointer items-center gap-3 px-3 py-2 text-left text-sm outline-none hover:bg-muted/60 focus-visible:bg-muted/60"
              >
                <span
                  className={cn(
                    "inline-flex size-5 shrink-0 items-center justify-center rounded-[4px] text-[0.7rem] font-semibold tabular-nums",
                    open ? "bg-evidence text-white" : "bg-evidence/10 text-evidence",
                  )}
                >
                  {citation.number}
                </span>
                <span className="min-w-0 flex-1 truncate font-medium">{citation.document_title}</span>
                <span className="shrink-0 text-xs text-muted-foreground">
                  {citation.page_number !== null ? `Page ${citation.page_number}` : "Web page"}
                </span>
                <ChevronDownIcon
                  className={cn("size-4 shrink-0 text-muted-foreground transition-transform", open && "rotate-180")}
                  aria-hidden
                />
              </Button>
              {open && (
                <div id={panelId} className="px-3 pb-3 pl-11">
                  {citation.heading && (
                    <p className="mb-1 text-xs font-medium text-muted-foreground">{citation.heading}</p>
                  )}
                  <blockquote className="border-l-2 border-evidence/50 pl-3 text-[0.8125rem] leading-relaxed whitespace-pre-wrap text-foreground/80">
                    {citation.snippet}
                  </blockquote>
                  <Link
                    href={`/knowledge-base/${citation.document_id}`}
                    className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-evidence hover:underline"
                  >
                    <FileTextIcon className="size-3.5" aria-hidden />
                    Open document
                  </Link>
                </div>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
