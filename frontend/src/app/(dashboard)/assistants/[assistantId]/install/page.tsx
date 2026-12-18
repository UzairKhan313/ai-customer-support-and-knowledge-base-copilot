import type { Metadata } from "next";

import { InstallAssistant } from "@/components/assistants/install-panel";

export const metadata: Metadata = { title: "Install the assistant" };

export default async function InstallAssistantPage({
  params,
}: PageProps<"/assistants/[assistantId]/install">) {
  const { assistantId } = await params;
  return <InstallAssistant assistantId={assistantId} />;
}
