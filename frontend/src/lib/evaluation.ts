import type { EvalRun, EvalRunSummary } from "@/types/api";

/** The four RAGAS-style scores (M55), each 0 (bad) to 1 (good). */
export const ANSWER_METRICS = [
  {
    key: "faithfulness",
    label: "Faithfulness",
    help: "Claims in the answer that the sources back up. Low = made-up facts.",
  },
  {
    key: "answer_relevancy",
    label: "Answer relevancy",
    help: "Does the answer address the question? Evasive answers score 0.",
  },
  {
    key: "context_precision",
    label: "Context precision",
    help: "Were the useful sources ranked first?",
  },
  {
    key: "context_recall",
    label: "Context recall",
    help: "How much of the correct answer was in the sources.",
  },
] as const satisfies readonly { key: keyof EvalRunSummary; label: string; help: string }[];

export type AnswerMetric = (typeof ANSWER_METRICS)[number]["key"];

export function formatScore(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : value.toFixed(2);
}

export const RUN_STATUS: Record<EvalRun["status"], string> = {
  queued: "Waiting to start",
  running: "Running",
  completed: "Finished",
  failed: "Failed",
};

export function isRunActive(run: EvalRun): boolean {
  return run.status === "queued" || run.status === "running";
}
