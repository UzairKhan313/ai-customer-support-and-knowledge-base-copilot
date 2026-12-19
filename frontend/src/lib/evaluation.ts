import type { EvalRun, EvalRunSummary, SetupKey } from "@/types/api";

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

// ---------- M56: experiments ----------

/** The setups an experiment can compare, simplest first. The colour follows the setup. */
export const SETUPS: { key: SetupKey; label: string; description: string; color: string }[] = [
  {
    key: "dense",
    label: "Meaning only",
    description: "Embeddings: finds text with a similar meaning",
    color: "var(--viz-setup-1)",
  },
  {
    key: "hybrid",
    label: "Hybrid",
    description: "Meaning + keywords (exact words, codes, prices)",
    color: "var(--viz-setup-2)",
  },
  {
    key: "hybrid_rerank",
    label: "Hybrid + reranker",
    description: "…then a second model re-orders the best results",
    color: "var(--viz-setup-3)",
  },
];

export const setupColor = (key: SetupKey) =>
  SETUPS.find((setup) => setup.key === key)?.color ?? "var(--muted-foreground)";

export const SEARCH_METRICS = [
  { key: "hit_rate", label: "Hit rate" },
  { key: "recall", label: "Recall" },
  { key: "precision", label: "Precision" },
  { key: "mrr", label: "MRR" },
] as const;
