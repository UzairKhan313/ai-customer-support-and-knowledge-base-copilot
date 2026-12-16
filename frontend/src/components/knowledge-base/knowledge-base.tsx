"use client";

import { PageHeader } from "@/components/dashboard/page-header";
import { AddUrlDialog } from "@/components/knowledge-base/add-url-dialog";
import { DocumentsTable } from "@/components/knowledge-base/documents-table";
import { UploadDropzone } from "@/components/knowledge-base/upload-dropzone";
import { useCurrentOrg } from "@/components/org/org-provider";

export function KnowledgeBase() {
  const { currentOrg } = useCurrentOrg();

  return (
    <>
      <PageHeader
        title="Knowledge Base"
        description="Upload documents and website pages your assistant answers from."
      >
        <AddUrlDialog orgId={currentOrg.id} />
      </PageHeader>
      <div className="grid gap-6">
        <UploadDropzone orgId={currentOrg.id} />
        <DocumentsTable orgId={currentOrg.id} />
      </div>
    </>
  );
}