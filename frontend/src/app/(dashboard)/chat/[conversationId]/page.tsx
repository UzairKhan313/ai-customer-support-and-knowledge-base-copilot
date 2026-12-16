import type { Metadata } from "next";

import { ChatWorkspace } from "@/components/chat/chat-workspace";

export const metadata: Metadata = { title: "Chat" };

export default async function ConversationPage({ params }: PageProps<"/chat/[conversationId]">) {
  const { conversationId } = await params;
  // key: switching conversations starts from a clean state (no leftover stream)
  return <ChatWorkspace key={conversationId} initialConversationId={conversationId} />;
}
