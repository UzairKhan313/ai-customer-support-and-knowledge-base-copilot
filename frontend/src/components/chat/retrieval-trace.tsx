"use client";

import { ArrowDownIcon, ArrowRightIcon, ArrowUpIcon, CheckIcon, ChevronDownIcon } from "lucide-react";
import { useState } from "react";
import { Button } from "react-aria-components";

import { useRetrievalLog } from "@/hooks/use-retrieval-log";
import { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { LoggedChunk, RetrievalLog } from "@/types/api";

/** Loads the trace of one answer and shows it (rendered only while the panel is open). */
export function RetrievalDebug({
  orgId,
  conversationId,
  messageId,
}: {
  orgId: string;
  conversationId: string;
  messageId: string;
}) {
  const log = useRetrievalLog(orgId, conversationId, messageId);

  if (log.isPending) {
    return <PanelNote>Loading the retrieval trace…</PanelNote>;
  }
  if (log.isError) {
    const missing = log.error instanceof ApiError && log.error.status === 404;
    return (
      <PanelNote>
        {missing
          ? "No trace for this answer. Answers are traced from the moment retrieval logging was added."
          : "The retrieval trace couldn't be loaded. Close and open the panel to try again."}
      </PanelNote>
    );
  }
  return <RetrievalTrace log={log.data} />;
}

function PanelNote({ children }: { children: React.ReactNode }) {
  return <p className="mt-3 rounded-lg border border-dashed px-3 py-2.5 text-sm text-muted-foreground">{children}</p>;
}

// ---------- the trace itself (pure: from the log only) ----------

const STAGES = [
  { key: "rewrite", label: "Rewrite", tone: "bg-foreground/20" },
  { key: "search", label: "Search", tone: "bg-foreground/40" },
  { key: "rerank", label: "Rerank", tone: "bg-foreground/60" },
  { key: "answer", label: "Answer", tone: "bg-foreground/85" },
] as const;

function formatMs(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

/** How the scores in this log should be read: they come from the last stage that ran. */
function scoreKind(config: RetrievalLog["config"]) {
  if (config.use_rerank) return { label: "Relevance", bounded: true };
  if (config.use_keyword) return { label: "Fused rank score", bounded: false };
  return { label: "Similarity", bounded: true };
}

export function RetrievalTrace({ log }: { log: RetrievalLog }) {
  const [showCandidates, setShowCandidates] = useState(false);
  const kind = scoreKind(log.config);
  const usedIds = new Set(log.results.map((chunk) => chunk.chunk_id));
  const stages = STAGES.map((stage) => ({
    ...stage,
    ms: stage.key === "answer" ? log.answer_ms : (log.timings_ms[stage.key] ?? null),
  })).filter((stage): stage is typeof stage & { ms: number } => stage.ms !== null);
  const totalMs = stages.reduce((sum, stage) => sum + stage.ms, 0);

  return (
    <div className="mt-3 overflow-hidden rounded-lg border text-sm">
      {/* What was searched */}
      <div className="space-y-1.5 px-4 py-3">
        {log.rewritten ? (
          <>
            <p className="text-muted-foreground">
              You asked <span className="text-foreground">“{log.question}”</span>
            </p>
            <p className="flex items-start gap-1.5">
              <ArrowRightIcon className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" aria-hidden />
              <span>
                <span className="text-muted-foreground">Rewritten and searched as </span>“{log.search_query}”
              </span>
            </p>
          </>
        ) : (
          <p>
            <span className="text-muted-foreground">Searched for </span>“{log.search_query}”
          </p>
        )}
      </div>

      {/* Where the time went */}
      {totalMs > 0 && (
        <div className="border-t px-4 py-3">
          <div className="mb-2 flex items-baseline justify-between gap-3">
            <p className="font-medium">Time</p>
            <p className="text-xs text-muted-foreground tabular-nums">{formatMs(totalMs)} in total</p>
          </div>
          <div className="flex h-2 gap-px overflow-hidden rounded-full" role="img" aria-label={stages.map((s) => `${s.label} ${formatMs(s.ms)}`).join(", ")}>
            {stages.map((stage) => (
              <span key={stage.key} className={stage.tone} style={{ flexGrow: Math.max(stage.ms, totalMs * 0.01) }} />
            ))}
          </div>
          <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted-foreground">
            {stages.map((stage) => (
              <li key={stage.key} className="flex items-center gap-1.5">
                <span className={cn("size-2 rounded-full", stage.tone)} aria-hidden />
                {stage.label}
                <span className="text-foreground tabular-nums">{formatMs(stage.ms)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* The pipeline that ran */}
      <div className="flex flex-wrap gap-1.5 border-t px-4 py-3 text-xs">
        <StageChip on={log.config.use_rewrite}>Follow-up rewriting</StageChip>
        <StageChip on>{log.config.use_keyword ? "Hybrid search" : "Meaning-only search"}</StageChip>
        <StageChip on={log.config.use_rerank}>Reranking</StageChip>
        <span className="px-1 py-0.5 text-muted-foreground">
          {log.config.use_rerank
            ? `Best ${log.config.top_k} of ${log.candidates.length} results kept`
            : `Top ${log.config.top_k} results kept`}
        </span>
      </div>

      {/* What the model read */}
      <div className="border-t px-4 py-3">
        <div className="mb-2 flex items-baseline justify-between gap-3">
          <p className="font-medium">Sent to the model</p>
          <p className="text-xs text-muted-foreground">{kind.label}</p>
        </div>
        {log.results.length === 0 ? (
          <p className="text-muted-foreground">Nothing matched, so the model wasn&apos;t asked.</p>
        ) : (
          <ol className="space-y-3">
            {log.results.map((chunk) => (
              <ResultRow key={chunk.chunk_id} chunk={chunk} bounded={kind.bounded} showMovement={log.config.use_rerank} />
            ))}
          </ol>
        )}
      </div>

      {/* Everything search found, before reranking */}
      {log.config.use_rerank && log.candidates.length > 0 && (
        <div className="border-t">
          <Button
            onPress={() => setShowCandidates((open) => !open)}
            aria-expanded={showCandidates}
            className="flex w-full cursor-pointer items-center justify-between gap-3 px-4 py-2.5 text-left text-xs font-medium text-muted-foreground outline-none hover:bg-muted/60 focus-visible:bg-muted/60"
          >
            {showCandidates ? "Hide" : "Show"} all {log.candidates.length} search results before reranking
            <ChevronDownIcon className={cn("size-4 transition-transform", showCandidates && "rotate-180")} aria-hidden />
          </Button>
          {showCandidates && (
            <ol className="divide-y border-t">
              {log.candidates.map((chunk) => (
                <li key={chunk.chunk_id} className="flex items-baseline gap-3 px-4 py-1.5 text-xs">
                  <span className="w-5 shrink-0 text-right text-muted-foreground tabular-nums">{chunk.rank}</span>
                  <span className="min-w-0 flex-1 truncate" title={chunk.snippet}>
                    {chunk.document_title}
                    <span className="text-muted-foreground"> {pageLabel(chunk)}</span>
                  </span>
                  {usedIds.has(chunk.chunk_id) && (
                    <span className="flex shrink-0 items-center gap-1 text-evidence">
                      <CheckIcon className="size-3" aria-hidden /> Kept
                    </span>
                  )}
                  <span className="w-14 shrink-0 text-right text-muted-foreground tabular-nums">{chunk.score.toFixed(4)}</span>
                </li>
              ))}
            </ol>
          )}
        </div>
      )}
    </div>
  );
}

function StageChip({ on, children }: { on: boolean; children: React.ReactNode }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-md border px-2 py-0.5",
        on ? "text-foreground" : "text-muted-foreground line-through decoration-muted-foreground/60",
      )}
    >
      {children}
      <span className="sr-only">{on ? " (on)" : " (off)"}</span>
    </span>
  );
}

function pageLabel(chunk: LoggedChunk): string {
  return chunk.page_number !== null ? `p. ${chunk.page_number}` : "";
}

function ResultRow({ chunk, bounded, showMovement }: { chunk: LoggedChunk; bounded: boolean; showMovement: boolean }) {
  return (
    <li className="grid grid-cols-[1.25rem_1fr_auto] gap-x-3 gap-y-1">
      <span className="pt-px text-right text-xs font-semibold text-evidence tabular-nums">{chunk.rank}</span>
      <div className="min-w-0">
        <p className="truncate font-medium">
          {chunk.document_title}
          <span className="font-normal text-muted-foreground"> {pageLabel(chunk)}</span>
        </p>
        {chunk.heading && <p className="truncate text-xs text-muted-foreground">{chunk.heading}</p>}
        <p className="mt-0.5 line-clamp-2 text-[0.8125rem] leading-snug text-foreground/75">{chunk.snippet}</p>
      </div>
      <div className="flex flex-col items-end gap-1 pt-px">
        <Score value={chunk.score} bounded={bounded} />
        {showMovement && <Movement chunk={chunk} />}
      </div>
    </li>
  );
}

function Score({ value, bounded }: { value: number; bounded: boolean }) {
  if (!bounded) return <span className="text-xs tabular-nums">{value.toFixed(4)}</span>;
  const percent = Math.round(Math.min(Math.max(value, 0), 1) * 100);
  return (
    <span className="flex items-center gap-2 text-xs tabular-nums">
      <span className="h-1.5 w-12 overflow-hidden rounded-full bg-muted" aria-hidden>
        <span className="block h-full rounded-full bg-evidence" style={{ width: `${percent}%` }} />
      </span>
      {value.toFixed(2)}
    </span>
  );
}

/** Where the reranker moved this chunk from (its rank in the search results). */
function Movement({ chunk }: { chunk: LoggedChunk }) {
  if (chunk.search_rank === null) return null;
  if (chunk.search_rank === chunk.rank) {
    return <span className="text-xs text-muted-foreground">Same place</span>;
  }
  const up = chunk.search_rank > chunk.rank;
  const Icon = up ? ArrowUpIcon : ArrowDownIcon;
  return (
    <span className={cn("flex items-center gap-0.5 text-xs", up ? "text-evidence" : "text-muted-foreground")}>
      <Icon className="size-3" aria-hidden />
      From #{chunk.search_rank}
    </span>
  );
}
