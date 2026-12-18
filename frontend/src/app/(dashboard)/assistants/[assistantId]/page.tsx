import type { Metadata } from "next";

import { EditAssistant } from "@/components/assistants/assistant-editor";

export const metadata: Metadata = { title: "Assistant" };

export default async function AssistantPage({ params }: PageProps<"/assistants/[assistantId]">) {
  const { assistantId } = await params;
  return <EditAssistant assistantId={assistantId} />;
}
