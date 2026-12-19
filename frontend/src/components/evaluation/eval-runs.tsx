"use client";

import { ChevronRightIcon, PlayIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";
import { toast } from "sonner";

import { RunProgress } from "@/components/evaluation/run-progress";
import { DEFAULT_SEARCH, describeSearch, SearchSettingsFields } from "@/components/evaluation/search-settings";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useRuns, useStartRun } from "@/hooks/use-evaluation";
import { formatWhen } from "@/lib/analytics";
import { ApiError } from "@/lib/api";
import { ANSWER_METRICS, formatScore, isRunActive } from "@/lib/evaluation";
import type { RetrievalCheckSettings } from "@/types/api";

/** M55: grade the assistant's answers on this dataset with a judge LLM, in the background. */
export function EvalRuns({
  orgId,
  datasetId,
  questionCount,
  canEdit,
}: {
  orgId: string;
  datasetId: string;
  questionCount: number;
  canEdit: boolean;
}) {
  const runs = useRuns(orgId, datasetId);
  const start = useStartRun(orgId, datasetId);
  const [settings, setSettings] = useState<RetrievalCheckSettings>(DEFAULT_SEARCH);
  const running = runs.data?.some(isRunActive) ?? false;

  function startRun() {
    start.mutate(settings, {
      onSuccess: () => toast.success("Evaluation started. It runs in the background."),
      onError: (error) =>
        toast.error(error instanceof ApiError ? error.message : "The evaluation couldn't start"),
    });
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Answer quality</CardTitle>
        <CardDescription>
          The assistant answers every question, then an AI judge grades each answer against the
          sources and your correct answer. About 5 AI calls per question
          {questionCount ? ` (≈ ${questionCount * 5} for this dataset)` : ""}: it takes a few minutes.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-5">
        {canEdit && (
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3 text-sm">
            <SearchSettingsFields value={settings} onChange={setSettings} />
            <Button onPress={startRun} isDisabled={start.isPending || running}>
              <PlayIcon />
              {running ? "A run is going…" : "Start evaluation"}
            </Button>
          </div>
        )}

        {runs.isError && <p className="text-sm text-destructive">Could not load the runs.</p>}
        {runs.data?.length === 0 && (
          <p className="text-sm text-muted-foreground">No evaluations yet.</p>
        )}
        {runs.data && runs.data.length > 0 && (
          <ul className="divide-y rounded-lg border">
            {runs.data.map((run) => (
              <li key={run.id}>
                <Link
                  href={`/evaluation/runs/${run.id}`}
                  className="flex items-center gap-4 px-3 py-3 outline-none transition-colors hover:bg-muted/50 focus-visible:bg-muted/50"
                >
                  <div className="min-w-0 flex-1 grid gap-1">
                    <RunProgress run={run} />
                    <p className="text-xs text-muted-foreground">
                      {describeSearch(run.settings)} · {formatWhen(run.created_at)}
                    </p>
                    {run.status === "failed" && run.error && (
                      <p className="line-clamp-1 text-xs text-destructive">{run.error}</p>
                    )}
                  </div>
                  {run.summary && (
                    <dl className="hidden gap-4 text-right sm:flex">
                      {ANSWER_METRICS.map((metric) => (
                        <div key={metric.key}>
                          <dt className="text-xs text-muted-foreground">{metric.label}</dt>
                          <dd className="font-semibold tabular-nums">{formatScore(run.summary?.[metric.key])}</dd>
                        </div>
                      ))}
                    </dl>
                  )}
                  <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
