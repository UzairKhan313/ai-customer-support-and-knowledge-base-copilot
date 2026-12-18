import type { Metadata } from "next";

import { ConversationTranscript } from "@/components/conversations/conversation-transcript";

export const metadata: Metadata = { title: "Conversation" };

export default async function BrowseConversationPage({
  params,
}: PageProps<"/conversations/[conversationId]">) {
  const { conversationId } = await params;
  return <ConversationTranscript conversationId={conversationId} />;
}
