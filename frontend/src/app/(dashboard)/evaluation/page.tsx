import { FlaskConicalIcon } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/dashboard/coming-soon";

export const metadata: Metadata = { title: "Evaluation" };

export default function EvaluationPage() {
  return (
    <ComingSoon
      title="Evaluation"
      description="Measure retrieval and answer quality."
      module="M56"
      icon={FlaskConicalIcon}
    />
  );
}
