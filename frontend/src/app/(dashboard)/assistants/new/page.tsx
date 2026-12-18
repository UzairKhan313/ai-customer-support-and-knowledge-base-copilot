import type { Metadata } from "next";

import { AssistantEditor } from "@/components/assistants/assistant-editor";

export const metadata: Metadata = { title: "New assistant" };

export default function NewAssistantPage() {
  return <AssistantEditor />;
}
