import type { Metadata } from "next";

import { KnowledgeBase } from "@/components/knowledge-base/knowledge-base";

export const metadata: Metadata = { title: "Knowledge Base" };

export default function KnowledgeBasePage() {
  return <KnowledgeBase />;
}