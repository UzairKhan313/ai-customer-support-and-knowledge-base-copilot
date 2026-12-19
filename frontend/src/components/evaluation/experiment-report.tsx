"use client";

import { ArrowLeftIcon, ChevronRightIcon, Trash2Icon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { type ComparisonRow, ComparisonChart } from "@/components/evaluation/comparison-chart";
import { RunProgress } from "@/components/evaluation/run-progress";
import { useCurrentOrg } from "@/components/org/org-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDeleteExperiment, useExperiment } from "@/hooks/use-evaluation";
import { formatWhen } from "@/lib/analytics";
import { ApiError } from "@/lib/api";
import { ANSWER_METRICS, formatScore, isRunActive, SEARCH_METRICS, setupColor } from "@/lib/evaluation";
import { hasRoleAtLeast } from "@/lib/roles";
import type { Experiment, ExperimentSetup } from "@/types/api";

type Metric = { key: string; label: string };
type ScoreOf = (setup: ExperimentSetup, key: string) => number | null;

const searchScore: ScoreOf = (setup, key) => {
  const value = (setup.retrieval as Record<string, number> | null)?.[key];
  return value ?? null;
};
const answerScore: ScoreOf = (setup, key) => {
  if (setup.run?.status !== "completed") return null;
  const value = (setup.run.summary as Record<string, number | null> | null)?.[key];
  return value ?? null;
};

/** M56: the setups of one experiment, side by side. */
export function ExperimentReport({ experimentId }: { experimentId: string }) {
  const router = useRouter();
  const { currentOrg } = useCurrentOrg();
  const { data, isPending, error } = useExperiment(currentOrg.id, experimentId);
  const remove = useDeleteExperiment(currentOrg.id, data?.dataset_id ?? "");
  const canEdit = hasRoleAtLeast(currentOrg.role, "admin");

  if (isPending) return <p className="text-sm text-muted-foreground">Loading the comparison…</p>;
  if (error || !data) {
    const notFound = error instanceof ApiError && error.status === 404;
    return (
      <p className="text-sm text-destructive">
        {notFound ? "This comparison doesn't exist in this workspace." : "Could not load it."}
      </p>
    );
  }

  const experiment = data;
  const datasetHref = `/evaluation/datasets/${experiment.dataset_id}`;
  const running = experiment.setups.some((setup) => setup.run && isRunActive(setup.run));
  const hasSearch = experiment.setups.some((setup) => setup.retrieval);

  function deleteExperiment() {
    if (!window.confirm("Delete this comparison and its results?")) return;
    remove.mutate(experiment.id, {
      onSuccess: () => {
        toast.success("Comparison deleted");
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
        {experiment.dataset_name ?? "Dataset"}
      </Link>
      <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Search setups compared</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            {experiment.dataset_name} · top {experiment.top_k} results · {formatWhen(experiment.created_at)}
          </p>
        </div>
        {canEdit && !running && (
          <Button variant="outline" size="sm" onPress={deleteExperiment} isDisabled={remove.isPending}>
            <Trash2Icon /> Delete
          </Button>
        )}
      </div>

      <div className="grid gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Search: did it find the right documents?</CardTitle>
            <CardDescription>Measured on the questions with documents ticked. 1 is perfect.</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-6">
            {hasSearch ? (
              <>
                <Takeaways experiment={experiment} metrics={SEARCH_METRICS} score={searchScore} />
                <ComparisonChart rows={rows(experiment, SEARCH_METRICS, searchScore)} setups={experiment.setups} />
                <ScoreTable experiment={experiment} metrics={SEARCH_METRICS} score={searchScore} />
              </>
            ) : (
              <p className="text-sm text-muted-foreground">
                No question has the documents with its answer ticked, so search can&apos;t be scored.
              </p>
            )}
          </CardContent>
        </Card>

        {experiment.grade_answers && (
          <Card>
            <CardHeader>
              <CardTitle>Answers: how good were they?</CardTitle>
              <CardDescription>
                Graded by the AI judge, one setup after another. Open a setup to see every answer.
              </CardDescription>
            </CardHeader>
            <CardContent className="grid gap-6">
              <ul className="grid gap-2 sm:grid-cols-3">
                {experiment.setups.map((setup) =>
                  setup.run ? (
                    <li key={setup.key}>
                      <Link
                        href={`/evaluation/runs/${setup.run.id}`}
                        className="flex items-center gap-2 rounded-lg border p-3 text-sm outline-none transition-colors hover:bg-muted/50 focus-visible:bg-muted/50"
                      >
                        <div className="min-w-0 flex-1 grid gap-1">
                          <SetupName setup={setup} />
                          <RunProgress run={setup.run} />
                        </div>
                        <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                      </Link>
                    </li>
                  ) : null,
                )}
              </ul>
              {experiment.setups.some((setup) => setup.run?.status === "completed") && (
                <>
                  <Takeaways experiment={experiment} metrics={ANSWER_METRICS} score={answerScore} />
                  <ComparisonChart rows={rows(experiment, ANSWER_METRICS, answerScore)} setups={experiment.setups} />
                  <ScoreTable experiment={experiment} metrics={ANSWER_METRICS} score={answerScore} />
                </>
              )}
            </CardContent>
          </Card>
        )}
      </div>
    </div>
  );
}

function rows(experiment: Experiment, metrics: readonly Metric[], score: ScoreOf): ComparisonRow[] {
  return metrics.map((metric) => ({
    metric: metric.label,
    ...Object.fromEntries(experiment.setups.map((setup) => [setup.key, score(setup, metric.key)])),
  }));
}

function SetupName({ setup }: { setup: ExperimentSetup }) {
  return (
    <span className="inline-flex items-center gap-1.5 font-medium">
      <span className="size-2.5 shrink-0 rounded-sm" style={{ backgroundColor: setupColor(setup.key) }} aria-hidden />
      {setup.label}
    </span>
  );
}

/** Setups as columns, scores as rows; the best of each row is marked (bold + "best"). */
function ScoreTable({
  experiment,
  metrics,
  score,
}: {
  experiment: Experiment;
  metrics: readonly Metric[];
  score: ScoreOf;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-left">
            <th className="py-2 pr-4 font-medium text-muted-foreground">Score</th>
            {experiment.setups.map((setup) => (
              <th key={setup.key} className="py-2 pr-4 text-right font-medium">
                <SetupName setup={setup} />
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y">
          {metrics.map((metric) => {
            const values = experiment.setups.map((setup) => score(setup, metric.key));
            const known = values.filter((v): v is number => v !== null);
            const best = known.length > 1 && new Set(known).size > 1 ? Math.max(...known) : null;
            return (
              <tr key={metric.key}>
                <td className="py-2 pr-4 text-muted-foreground">{metric.label}</td>
                {values.map((value, index) => (
                  <td
                    key={experiment.setups[index].key}
                    className={value !== null && value === best ? "py-2 pr-4 text-right font-semibold" : "py-2 pr-4 text-right"}
                  >
                    <span className="tabular-nums">{formatScore(value)}</span>
                    {value !== null && value === best && (
                      <span className="ml-1.5 rounded bg-muted px-1 text-[10px] font-medium uppercase">best</span>
                    )}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** In words: what changed compared with the simplest setup. */
function Takeaways({
  experiment,
  metrics,
  score,
}: {
  experiment: Experiment;
  metrics: readonly Metric[];
  score: ScoreOf;
}) {
  const [baseline, ...others] = experiment.setups;
  const lines: string[] = [];
  for (const metric of metrics) {
    const before = score(baseline, metric.key);
    if (before === null) continue;
    let best: { setup: ExperimentSetup; value: number } | null = null;
    for (const setup of others) {
      const value = score(setup, metric.key);
      if (value !== null && (!best || value > best.value)) best = { setup, value };
    }
    if (best && Math.abs(best.value - before) >= 0.01) {
      const change = best.value > before ? "raised" : "lowered";
      lines.push(
        `${best.setup.label} ${change} ${metric.label.toLowerCase()} from ${formatScore(before)} to ${formatScore(best.value)}.`,
      );
    }
  }
  return (
    <p className="text-sm">
      {lines.length > 0
        ? `Compared with ${baseline.label.toLowerCase()}: ${lines.join(" ")}`
        : `No real difference from ${baseline.label.toLowerCase()} on this dataset.`}
    </p>
  );
}
