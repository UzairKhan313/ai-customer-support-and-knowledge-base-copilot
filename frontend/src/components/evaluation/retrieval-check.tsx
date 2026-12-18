"use client";

import { CheckCircle2Icon, PlayIcon, XCircleIcon } from "lucide-react";
import { useState } from "react";

import { NativeSelect } from "@/components/shared/native-select";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useRetrievalCheck } from "@/hooks/use-evaluation";
import { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";
import type { RetrievalCheck as RetrievalCheckResult, RetrievalCheckSettings } from "@/types/api";

const METRICS = [
  { key: "hit_rate", label: "Hit rate", help: "Questions where a right document was found at all" },
  { key: "recall", label: "Recall", help: "Share of the right documents that were found" },
  { key: "precision", label: "Precision", help: "Share of what was found that is right (less noise)" },
  { key: "mrr", label: "MRR", help: "How high the first right document ranks (1 = always first)" },
] as const;

/** M54: how well does search find the documents that contain each answer? */
export function RetrievalCheck({ orgId, datasetId }: { orgId: string; datasetId: string }) {
  const check = useRetrievalCheck(orgId, datasetId);
  const [settings, setSettings] = useState<RetrievalCheckSettings>({
    use_keyword: true,
    use_rerank: true,
    top_k: 5,
  });
  const result = check.data;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Search quality</CardTitle>
        <CardDescription>
          Searches every question, like the chat does, and checks whether it found the documents you
          ticked. No AI answer is generated, so it&apos;s quick and free.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-5">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-3 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="size-4 accent-foreground"
              checked={settings.use_keyword}
              onChange={(event) => setSettings({ ...settings, use_keyword: event.target.checked })}
            />
            Keyword search too (hybrid)
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              className="size-4 accent-foreground"
              checked={settings.use_rerank}
              onChange={(event) => setSettings({ ...settings, use_rerank: event.target.checked })}
            />
            Reranker
          </label>
          <label className="flex items-center gap-2">
            Compare the top
            <NativeSelect
              value={settings.top_k}
              onChange={(event) => setSettings({ ...settings, top_k: Number(event.target.value) })}
            >
              {[1, 3, 5, 10].map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </NativeSelect>
            results
          </label>
          <Button onPress={() => check.mutate(settings)} isDisabled={check.isPending}>
            <PlayIcon />
            {check.isPending ? "Searching…" : "Run check"}
          </Button>
        </div>

        {check.isError && (
          <p className="text-sm text-destructive" role="alert">
            {check.error instanceof ApiError ? check.error.message : "The check couldn't run"}
          </p>
        )}
        {result && <CheckResult result={result} />}
      </CardContent>
    </Card>
  );
}

function CheckResult({ result }: { result: RetrievalCheckResult }) {
  const { summary, settings } = result;
  return (
    <div className="grid gap-5" aria-live="polite">
      <p className="text-xs text-muted-foreground">
        {summary.questions} question{summary.questions === 1 ? "" : "s"} checked with{" "}
        {settings.use_keyword ? "hybrid" : "meaning-only"} search
        {settings.use_rerank ? " + reranker" : ""}, top {settings.top_k}
        {result.skipped > 0 &&
          `. ${result.skipped} skipped: no documents ticked for ${result.skipped === 1 ? "it" : "them"}`}
        .
      </p>
      <dl className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {METRICS.map((metric) => (
          <div key={metric.key} className="rounded-lg border p-3">
            <dt className="text-sm text-muted-foreground">{metric.label}</dt>
            <dd className="mt-1 text-2xl font-semibold tabular-nums">
              {metric.key === "mrr"
                ? summary.mrr.toFixed(2)
                : `${Math.round(summary[metric.key] * 100)}%`}
            </dd>
            <dd className="mt-1 text-xs text-muted-foreground">{metric.help}</dd>
          </div>
        ))}
      </dl>

      <ol className="divide-y rounded-lg border">
        {result.results.map((item) => (
          <li key={item.question_id} className="flex gap-3 px-3 py-2.5 text-sm">
            {item.hit ? (
              <CheckCircle2Icon className="mt-0.5 size-4 shrink-0 text-evidence" aria-label="Found" />
            ) : (
              <XCircleIcon className="mt-0.5 size-4 shrink-0 text-destructive" aria-label="Missed" />
            )}
            <div className="min-w-0 flex-1">
              <p className="font-medium break-words">{item.question}</p>
              <p className="mt-0.5 text-xs text-muted-foreground">
                {item.first_relevant_rank
                  ? `Right document found at position ${item.first_relevant_rank}`
                  : "No right document in the results"}
                {` · recall ${Math.round(item.recall * 100)}%`}
              </p>
              {item.found.length > 0 && (
                <ol className="mt-1.5 flex flex-wrap gap-1.5" aria-label="Found, best first">
                  {item.found.map((document, index) => (
                    <li
                      key={document.document_id}
                      className={cn(
                        "rounded-md px-1.5 py-0.5 text-xs",
                        document.relevant ? "bg-evidence/10 font-medium text-foreground" : "bg-muted text-muted-foreground",
                      )}
                    >
                      {index + 1}. {document.title}
                      {document.relevant && <span className="sr-only"> (right document)</span>}
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </li>
        ))}
      </ol>
    </div>
  );
}
