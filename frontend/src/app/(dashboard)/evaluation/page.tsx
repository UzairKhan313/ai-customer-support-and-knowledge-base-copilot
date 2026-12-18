import type { Metadata } from "next";

import { DatasetsList } from "@/components/evaluation/datasets-list";

export const metadata: Metadata = { title: "Evaluation" };

export default function EvaluationPage() {
  return <DatasetsList />;
}
