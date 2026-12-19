import type { Metadata } from "next";

import { RunReport } from "@/components/evaluation/run-report";

export const metadata: Metadata = { title: "Evaluation run" };

export default async function RunPage({ params }: PageProps<"/evaluation/runs/[runId]">) {
  const { runId } = await params;
  return <RunReport runId={runId} />;
}
