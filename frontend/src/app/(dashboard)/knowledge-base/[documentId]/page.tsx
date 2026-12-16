import type { Metadata } from "next";

import { DocumentDetail } from "@/components/knowledge-base/document-detail";

export const metadata: Metadata = { title: "Document" };

export default async function DocumentPage({ params }: PageProps<"/knowledge-base/[documentId]">) {
  const { documentId } = await params;
  return <DocumentDetail documentId={documentId} />;
}