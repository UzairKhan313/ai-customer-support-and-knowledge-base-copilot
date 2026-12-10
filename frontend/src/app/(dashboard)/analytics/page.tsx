import { ChartColumnIcon } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/dashboard/coming-soon";

export const metadata: Metadata = { title: "Analytics" };

export default function AnalyticsPage() {
  return (
    <ComingSoon
      title="Analytics"
      description="Usage, feedback and unanswered questions."
      module="M52"
      icon={ChartColumnIcon}
    />
  );
}
