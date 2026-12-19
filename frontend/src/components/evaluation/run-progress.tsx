import { CheckCircle2Icon, CircleAlertIcon, LoaderCircleIcon } from "lucide-react";

import { isRunActive, RUN_STATUS } from "@/lib/evaluation";
import type { EvalRun } from "@/types/api";

/** Status in words + an icon, and a progress bar while the run is going. */
export function RunProgress({ run }: { run: EvalRun }) {
  const active = isRunActive(run);
  const share = run.question_count ? run.completed_count / run.question_count : 0;
  return (
    <div className="grid gap-1.5">
      <p className="flex items-center gap-1.5 text-sm">
        {active ? (
          <LoaderCircleIcon className="size-4 animate-spin text-muted-foreground" aria-hidden />
        ) : run.status === "completed" ? (
          <CheckCircle2Icon className="size-4 text-evidence" aria-hidden />
        ) : (
          <CircleAlertIcon className="size-4 text-destructive" aria-hidden />
        )}
        <span className="font-medium">{RUN_STATUS[run.status]}</span>
        <span className="text-muted-foreground tabular-nums">
          · {run.completed_count} of {run.question_count} questions
        </span>
      </p>
      {active && (
        <div
          className="h-1.5 w-full max-w-xs overflow-hidden rounded-full bg-muted"
          role="progressbar"
          aria-label="Questions graded"
          aria-valuemin={0}
          aria-valuemax={run.question_count}
          aria-valuenow={run.completed_count}
        >
          <div className="h-full rounded-full bg-foreground transition-[width]" style={{ width: `${share * 100}%` }} />
        </div>
      )}
    </div>
  );
}
