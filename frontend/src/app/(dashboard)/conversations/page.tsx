import type { Metadata } from "next";

import { ConversationsBrowser } from "@/components/conversations/conversations-browser";

export const metadata: Metadata = { title: "Conversations" };

export default function ConversationsPage() {
  return <ConversationsBrowser />;
}
