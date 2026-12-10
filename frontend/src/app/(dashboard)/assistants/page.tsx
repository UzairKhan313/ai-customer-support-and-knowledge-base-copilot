import { BotIcon } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/dashboard/coming-soon";

export const metadata: Metadata = { title: "Assistants" };

export default function AssistantsPage() {
  return (
    <ComingSoon
      title="Assistants"
      description="Create and customize the AI assistants for this workspace."
      module="M44"
      icon={BotIcon}
    />
  );
}
