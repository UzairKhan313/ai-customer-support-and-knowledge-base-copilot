import type { Metadata } from "next";

import { ExperimentReport } from "@/components/evaluation/experiment-report";

export const metadata: Metadata = { title: "Search setups compared" };

export default async function ExperimentPage({
  params,
}: PageProps<"/evaluation/experiments/[experimentId]">) {
  const { experimentId } = await params;
  return <ExperimentReport experimentId={experimentId} />;
}
