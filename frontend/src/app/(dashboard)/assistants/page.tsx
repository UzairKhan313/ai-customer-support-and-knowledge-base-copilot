import type { Metadata } from "next";

import { AssistantsList } from "@/components/assistants/assistants-list";

export const metadata: Metadata = { title: "Assistants" };

export default function AssistantsPage() {
  return <AssistantsList />;
}
