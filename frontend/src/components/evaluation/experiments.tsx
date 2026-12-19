"use client";

import { ChevronRightIcon, GitCompareArrowsIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { NativeSelect } from "@/components/shared/native-select";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useExperiments, useStartExperiment } from "@/hooks/use-evaluation";
import { formatWhen } from "@/lib/analytics";
import { ApiError } from "@/lib/api";
import { isRunActive, SETUPS, setupColor } from "@/lib/evaluation";
import type { Experiment, SetupKey } from "@/types/api";

/** M56: search the same questions with several setups and compare the scores. */
export function Experiments({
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
  const router = useRouter();
  const experiments = useExperiments(orgId, datasetId);
  const start = useStartExperiment(orgId, datasetId);
  const [chosen, setChosen] = useState<SetupKey[]>(SETUPS.map((setup) => setup.key));
  const [topK, setTopK] = useState(5);
  const [gradeAnswers, setGradeAnswers] = useState(false);

  function toggle(key: SetupKey) {
    setChosen((current) =>
      current.includes(key)
        ? current.filter((k) => k !== key)
        : SETUPS.map((s) => s.key).filter((k) => k === key || current.includes(k)), // keep the order
    );
  }

  function compare() {
    start.mutate(
      { setups: chosen, top_k: topK, grade_answers: gradeAnswers },
      {
        onSuccess: (experiment) => router.push(`/evaluation/experiments/${experiment.id}`),
        onError: (error) =>
          toast.error(error instanceof ApiError ? error.message : "The comparison couldn't start"),
      },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Compare search setups</CardTitle>
        <CardDescription>
          The same questions, searched different ways, side by side: see which parts of the
          search really help on your documents.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-5">
        {canEdit && (
          <div className="grid gap-4 text-sm">
            <fieldset className="grid gap-2 sm:grid-cols-3">
              <legend className="sr-only">Setups to compare</legend>
              {SETUPS.map((setup) => (
                <label
                  key={setup.key}
                  className="flex cursor-pointer gap-2.5 rounded-lg border p-3 has-checked:border-foreground/40 has-checked:bg-muted/40"
                >
                  <input
                    type="checkbox"
                    className="mt-0.5 size-4 accent-foreground"
                    checked={chosen.includes(setup.key)}
                    onChange={() => toggle(setup.key)}
                  />
                  <span>
                    <span className="flex items-center gap-1.5 font-medium">
                      <span className="size-2.5 rounded-sm" style={{ backgroundColor: setup.color }} aria-hidden />
                      {setup.label}
                    </span>
                    <span className="mt-0.5 block text-xs text-muted-foreground">{setup.description}</span>
                  </span>
                </label>
              ))}
            </fieldset>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
              <label className="flex items-center gap-2">
                Use the top
                <NativeSelect value={topK} onChange={(event) => setTopK(Number(event.target.value))}>
                  {[1, 3, 5, 10].map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </NativeSelect>
                results
              </label>
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  className="size-4 accent-foreground"
                  checked={gradeAnswers}
                  onChange={(event) => setGradeAnswers(event.target.checked)}
                />
                Also grade the answers
                <span className="text-xs text-muted-foreground">
                  (≈ {questionCount * 5 * chosen.length} AI calls, runs in the background)
                </span>
              </label>
              <Button onPress={compare} isDisabled={start.isPending || chosen.length < 2}>
                <GitCompareArrowsIcon />
                {start.isPending ? "Comparing…" : "Compare"}
              </Button>
            </div>
            {chosen.length < 2 && <p className="text-xs text-muted-foreground">Choose at least 2 setups.</p>}
          </div>
        )}

        {experiments.isError && <p className="text-sm text-destructive">Could not load the comparisons.</p>}
        {experiments.data && experiments.data.length > 0 && (
          <ul className="divide-y rounded-lg border">
            {experiments.data.map((experiment) => (
              <li key={experiment.id}>
                <Link
                  href={`/evaluation/experiments/${experiment.id}`}
                  className="flex items-center gap-4 px-3 py-3 text-sm outline-none transition-colors hover:bg-muted/50 focus-visible:bg-muted/50"
                >
                  <div className="min-w-0 flex-1">
                    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 font-medium">
                      {experiment.setups.map((setup) => (
                        <span key={setup.key} className="inline-flex items-center gap-1.5">
                          <span
                            className="size-2.5 rounded-sm"
                            style={{ backgroundColor: setupColor(setup.key) }}
                            aria-hidden
                          />
                          {setup.label}
                        </span>
                      ))}
                    </p>
                    <p className="mt-0.5 text-xs text-muted-foreground">
                      Top {experiment.top_k} · {status(experiment)} · {formatWhen(experiment.created_at)}
                    </p>
                  </div>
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

function status(experiment: Experiment): string {
  if (!experiment.grade_answers) return "Search scores";
  const runs = experiment.setups.map((setup) => setup.run).filter((run) => run !== null);
  if (runs.some(isRunActive)) return "Grading answers…";
  if (runs.some((run) => run.status === "failed")) return "Search + answers (some failed)";
  return "Search + answer scores";
}
