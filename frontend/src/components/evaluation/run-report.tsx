"use client";

import { ArrowLeftIcon, CheckIcon, Trash2Icon, XIcon } from "lucide-react";
import type { ReactNode } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { RunProgress } from "@/components/evaluation/run-progress";
import { describeSearch } from "@/components/evaluation/search-settings";
import { useCurrentOrg } from "@/components/org/org-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { useDeleteRun, useRun } from "@/hooks/use-evaluation";
import { formatWhen } from "@/lib/analytics";
import { ApiError } from "@/lib/api";
import { ANSWER_METRICS, formatScore, isRunActive } from "@/lib/evaluation";
import { hasRoleAtLeast } from "@/lib/roles";
import { cn } from "@/lib/utils";
import type { EvalResult, EvalRunSummary } from "@/types/api";

const SEARCH_METRICS = [
  { key: "hit_rate", label: "Hit rate" },
  { key: "retrieval_recall", label: "Search recall" },
  { key: "mrr", label: "MRR" },
] as const satisfies readonly { key: keyof EvalRunSummary; label: string }[];

/** M55: one evaluation run: the averages, then every question with its answer and scores. */
export function RunReport({ runId }: { runId: string }) {
  const router = useRouter();
  const { currentOrg } = useCurrentOrg();
  const { data, isPending, error } = useRun(currentOrg.id, runId);
  const remove = useDeleteRun(currentOrg.id, data?.run.dataset_id ?? "");
  const canEdit = hasRoleAtLeast(currentOrg.role, "admin");

  if (isPending) return <p className="text-sm text-muted-foreground">Loading the evaluation…</p>;
  if (error || !data) {
    const notFound = error instanceof ApiError && error.status === 404;
    return (
      <p className="text-sm text-destructive">
        {notFound ? "This evaluation doesn't exist in this workspace." : "Could not load it."}
      </p>
    );
  }

  const { run, dataset_name: datasetName, results } = data;
  const datasetHref = `/evaluation/datasets/${run.dataset_id}`;

  function deleteRun() {
    if (!window.confirm("Delete this evaluation and its results?")) return;
    remove.mutate(run.id, {
      onSuccess: () => {
        toast.success("Evaluation deleted");
        router.push(datasetHref);
      },
      onError: (failure) =>
        toast.error(failure instanceof ApiError ? failure.message : "It couldn't be deleted"),
    });
  }

  return (
    <div className="max-w-5xl">
      <Link
        href={datasetHref}
        className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
      >
        <ArrowLeftIcon className="size-4" />
        {datasetName}
      </Link>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="grid gap-2">
          <h1 className="text-2xl font-bold tracking-tight">Evaluation of {datasetName}</h1>
          <p className="text-sm text-muted-foreground">
            {describeSearch(run.settings)} · started {formatWhen(run.created_at)}
          </p>
          <RunProgress run={run} />
          {run.error && (
            <p className="text-sm text-destructive" role="alert">
              {run.error}
            </p>
          )}
        </div>
        {canEdit && !isRunActive(run) && (
          <Button variant="outline" size="sm" onPress={deleteRun} isDisabled={remove.isPending}>
            <Trash2Icon /> Delete
          </Button>
        )}
      </div>

      {run.summary && (
        <section aria-label="Averages" className="mb-8 grid gap-3">
          <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {ANSWER_METRICS.map((metric) => (
              <div key={metric.key} className="rounded-lg border p-3">
                <dt className="text-sm text-muted-foreground">{metric.label}</dt>
                <dd className="mt-1 text-2xl font-semibold tabular-nums">
                  {formatScore(run.summary?.[metric.key])}
                </dd>
                <dd className="mt-1 text-xs text-muted-foreground">{metric.help}</dd>
              </div>
            ))}
          </dl>
          <p className="text-xs text-muted-foreground">
            Search:{" "}
            {SEARCH_METRICS.map((metric) => `${metric.label} ${formatScore(run.summary?.[metric.key])}`).join(" · ")}
            {run.summary.avg_answer_ms !== null &&
              ` · average answer ${(run.summary.avg_answer_ms / 1000).toFixed(1)} s`}
            {run.summary.failed_questions > 0 && ` · ${run.summary.failed_questions} not answered`}
          </p>
        </section>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Questions</CardTitle>
        </CardHeader>
        <CardContent>
          {results.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              {isRunActive(run) ? "The first results appear here as soon as they're graded." : "No results."}
            </p>
          ) : (
            <ol className="divide-y">
              {results.map((result) => (
                <ResultRow key={result.id} result={result} />
              ))}
            </ol>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

function ResultRow({ result }: { result: EvalResult }) {
  return (
    <li className="py-3">
      <details className="group">
        <summary className="flex cursor-pointer list-none flex-wrap items-start gap-x-6 gap-y-2 rounded-md outline-none focus-visible:ring-3 focus-visible:ring-ring/50 [&::-webkit-details-marker]:hidden">
          <div className="min-w-0 flex-1 basis-64">
            <p className="font-medium break-words">
              <span className="mr-1.5 text-muted-foreground tabular-nums">{result.position + 1}.</span>
              {result.question}
            </p>
            <p className="mt-0.5 line-clamp-1 text-sm text-muted-foreground group-open:hidden">
              {result.answer ?? "Not answered"}
            </p>
          </div>
          <dl className="flex gap-4 text-right">
            {ANSWER_METRICS.map((metric) => (
              <div key={metric.key} className="w-16">
                <dt className="text-[11px] leading-tight text-muted-foreground">{metric.label}</dt>
                <dd className="font-medium tabular-nums">{formatScore(result[metric.key])}</dd>
              </div>
            ))}
          </dl>
        </summary>
        <ResultDetails result={result} />
      </details>
    </li>
  );
}

function ResultDetails({ result }: { result: EvalResult }) {
  const { judgements } = result;
  return (
    <div className="mt-4 grid gap-4 rounded-lg bg-muted/40 p-4 text-sm">
      {result.error && (
        <p className="text-destructive" role="alert">
          {result.error}
        </p>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        <Block title="Assistant's answer">{result.answer ?? "Not answered"}</Block>
        <Block title="Correct answer">{result.expected_answer}</Block>
      </div>
      {judgements.faithfulness && judgements.faithfulness.length > 0 && (
        <Block title="Claims in the answer (faithfulness)">
          <Verdicts items={judgements.faithfulness.map((c) => ({ text: c.claim, ok: c.supported }))} yes="Backed by the sources" no="Not in the sources" />
        </Block>
      )}
      {judgements.context_recall && judgements.context_recall.length > 0 && (
        <Block title="Correct answer found in the sources (context recall)">
          <Verdicts
            items={judgements.context_recall.map((s) => ({ text: s.statement, ok: s.in_sources }))}
            yes="In the sources"
            no="Missing from the sources"
          />
        </Block>
      )}
      {judgements.answer_relevancy && (
        <Block title="Questions this answer fits (answer relevancy)">
          {judgements.answer_relevancy.noncommittal ? (
            <p>The judge found the answer evasive or vague.</p>
          ) : (
            <ul className="list-disc pl-5">
              {judgements.answer_relevancy.questions.map((question) => (
                <li key={question}>{question}</li>
              ))}
            </ul>
          )}
        </Block>
      )}
      {result.sources.length > 0 && (
        <Block title="Sources given to the assistant, best first">
          <ol className="grid gap-1.5">
            {result.sources.map((source, index) => {
              const useful = judgements.context_precision?.[index];
              return (
                <li key={index} className="flex gap-2">
                  <span className="shrink-0 tabular-nums text-muted-foreground">{index + 1}.</span>
                  <span className="min-w-0">
                    <span className="font-medium">{source.title}</span>
                    {useful !== undefined && (
                      <span className={cn("ml-2 text-xs", useful ? "text-evidence" : "text-muted-foreground")}>
                        {useful ? "useful" : "not useful"}
                      </span>
                    )}
                    <span className="block line-clamp-2 text-muted-foreground">{source.text}</span>
                  </span>
                </li>
              );
            })}
          </ol>
        </Block>
      )}
    </div>
  );
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <h3 className="mb-1 text-xs font-medium text-muted-foreground">{title}</h3>
      <div className="break-words">{children}</div>
    </div>
  );
}

function Verdicts({ items, yes, no }: { items: { text: string; ok: boolean }[]; yes: string; no: string }) {
  return (
    <ul className="grid gap-1">
      {items.map((item, index) => (
        <li key={index} className="flex gap-2">
          {item.ok ? (
            <CheckIcon className="mt-0.5 size-4 shrink-0 text-evidence" aria-label={yes} />
          ) : (
            <XIcon className="mt-0.5 size-4 shrink-0 text-destructive" aria-label={no} />
          )}
          <span>{item.text}</span>
        </li>
      ))}
    </ul>
  );
}
