"use client";

import { FileTextIcon, GlobeIcon } from "lucide-react";
import Link from "next/link";

import { DocumentActions } from "@/components/knowledge-base/document-actions";
import { StatusBadge } from "@/components/knowledge-base/status-badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDocuments } from "@/hooks/use-documents";
import { formatDate, isBusy, SOURCE_TYPE_LABELS } from "@/lib/documents";

export function DocumentsTable({ orgId }: { orgId: string }) {
  const { data: documents, isPending, isError } = useDocuments(orgId);
  const processing = documents?.filter(isBusy).length ?? 0;

  return (
    <Card>
      <CardHeader>
        <CardTitle>Documents</CardTitle>
        <CardDescription>
          {documents
            ? `${documents.length} in this workspace` +
              (processing ? ` · ${processing} processing (updates automatically)` : "")
            : "Everything your assistant can answer from"}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isPending && <p className="text-sm text-muted-foreground">Loading documents…</p>}
        {isError && <p className="text-sm text-destructive">Could not load documents.</p>}
        {documents?.length === 0 && (
          <p className="py-6 text-center text-sm text-muted-foreground">
            No documents yet. Upload a file or add a web page to get started.
          </p>
        )}
        {documents && documents.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b text-left text-xs text-muted-foreground">
                  <th className="py-2 pr-4 font-medium">Title</th>
                  <th className="py-2 pr-4 font-medium">Type</th>
                  <th className="py-2 pr-4 font-medium">Status</th>
                  <th className="py-2 pr-4 text-right font-medium">Chunks</th>
                  <th className="py-2 pr-4 font-medium">Added</th>
                  <th className="py-2">
                    <span className="sr-only">Actions</span>
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y">
                {documents.map((document) => {
                  const Icon = document.source_type === "url" ? GlobeIcon : FileTextIcon;
                  return (
                    <tr key={document.id} className="align-top">
                      <td className="max-w-xs py-3 pr-4">
                        <Link
                          href={`/knowledge-base/${document.id}`}
                          className="flex items-center gap-2 font-medium hover:underline"
                        >
                          <Icon className="size-4 shrink-0 text-muted-foreground" />
                          <span className="truncate">{document.title}</span>
                        </Link>
                        <p className="mt-0.5 truncate pl-6 text-xs text-muted-foreground">
                          {document.filename ?? document.source_url}
                        </p>
                      </td>
                      <td className="py-3 pr-4 whitespace-nowrap">
                        {SOURCE_TYPE_LABELS[document.source_type]}
                      </td>
                      <td className="py-3 pr-4">
                        <StatusBadge status={document.status} />
                        {document.is_updating && (
                          <p className="mt-1 text-xs text-muted-foreground">Updating…</p>
                        )}
                        {document.update_error && (
                          <p className="mt-1 max-w-56 text-xs text-amber-700 dark:text-amber-400">
                            Update failed, previous version in use: {document.update_error}
                          </p>
                        )}
                        {document.error && (
                          <p className="mt-1 max-w-56 text-xs text-destructive">{document.error}</p>
                        )}
                      </td>
                      <td className="py-3 pr-4 text-right tabular-nums">
                        {document.status === "ready" ? document.chunk_count : "—"}
                      </td>
                      <td className="py-3 pr-4 whitespace-nowrap text-muted-foreground">
                        {formatDate(document.created_at)}
                      </td>
                      <td className="py-2">
                        <DocumentActions orgId={orgId} document={document} />
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}