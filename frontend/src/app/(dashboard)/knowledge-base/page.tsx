import { BookOpenIcon } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/dashboard/coming-soon";

export const metadata: Metadata = { title: "Knowledge Base" };

export default function KnowledgeBasePage() {
  return (
    <ComingSoon
      title="Knowledge Base"
      description="Upload documents and website pages your assistant answers from."
      module="M30"
      icon={BookOpenIcon}
    />
  );
}
