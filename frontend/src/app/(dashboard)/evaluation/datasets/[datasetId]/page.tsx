import type { Metadata } from "next";

import { DatasetDetail } from "@/components/evaluation/dataset-detail";

export const metadata: Metadata = { title: "Evaluation dataset" };

export default async function DatasetPage({ params }: PageProps<"/evaluation/datasets/[datasetId]">) {
  const { datasetId } = await params;
  return <DatasetDetail datasetId={datasetId} />;
}
