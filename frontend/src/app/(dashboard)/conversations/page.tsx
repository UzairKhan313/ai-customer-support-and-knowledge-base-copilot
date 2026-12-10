import { MessagesSquareIcon } from "lucide-react";
import type { Metadata } from "next";

import { ComingSoon } from "@/components/dashboard/coming-soon";

export const metadata: Metadata = { title: "Conversations" };

export default function ConversationsPage() {
  return (
    <ComingSoon
      title="Conversations"
      description="Browse what customers asked and how the assistant answered."
      module="M52"
      icon={MessagesSquareIcon}
    />
  );
}
