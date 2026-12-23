"use client";

import { ArrowLeftIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";

import { DocumentActions } from "@/components/knowledge-base/document-actions";
import { StatusBadge } from "@/components/knowledge-base/status-badge";
import { useCurrentOrg } from "@/components/org/org-provider";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDocument, useDocumentChunks } from "@/hooks/use-documents";
import { ApiError } from "@/lib/api";
import { formatBytes, formatDate, isBusy, SOURCE_TYPE_LABELS } from "@/lib/documents";

export function DocumentDetail({ documentId }: { documentId: string }) {
  const router = useRouter();
  const { currentOrg } = useCurrentOrg();
  const { data: document, isPending, error } = useDocument(currentOrg.id, documentId);
  const chunks = useDocumentChunks(
    currentOrg.id,
    documentId,
    document?.content_updated_at ?? null,
    document?.status === "ready",
  );

  const backLink = (
    <Link
      href="/knowledge-base"
      className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
    >
      <ArrowLeftIcon className="size-4" />
      Knowledge Base
    </Link>
  );

  if (isPending) return <p className="text-sm text-muted-foreground">Loading document…</p>;
  if (error || !document) {
    const notFound = error instanceof ApiError && error.status === 404;
    return (
      <div>
        {backLink}
        <p className="text-sm text-destructive">
          {notFound ? "This document doesn't exist in this workspace." : "Could not load it."}
        </p>
      </div>
    );
  }

  return (
    <div className="grid gap-6">
      <div>
        {backLink}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="truncate text-2xl font-bold tracking-tight">{document.title}</h1>
            <div className="mt-2 flex items-center gap-2">
              <StatusBadge status={document.status} />
              {isBusy(document) && (
                <span className="text-xs text-muted-foreground">
                  {document.is_updating
                    ? "Processing the new version. The current one is used until it's ready."
                    : "Updates automatically"}
                </span>
              )}
            </div>
          </div>
          <DocumentActions
            orgId={currentOrg.id}
            document={document}
            onDeleted={() => router.push("/knowledge-base")}
          />
        </div>
      </div>

      {document.error && (
        <p role="alert" className="rounded-lg bg-destructive/10 p-3 text-sm text-destructive">
          {document.error}
        </p>
      )}
      {document.update_error && (
        <p role="alert" className="rounded-lg bg-amber-500/10 p-3 text-sm">
          The last update failed, so your assistant still uses the previous version:{" "}
          {document.update_error}
        </p>
      )}
      {document.status === "duplicate" &&
        (document.duplicate_of_id ? (
          <p className="rounded-lg bg-amber-500/10 p-3 text-sm">
            This has the same content as{" "}
            <Link href={`/knowledge-base/${document.duplicate_of_id}`} className="underline">
              another document
            </Link>
            , so it wasn&apos;t processed again.
          </p>
        ) : (
          <p className="rounded-lg bg-amber-500/10 p-3 text-sm">
            The original of this duplicate was deleted or replaced by a new version. Press retry
            (↻) only if this content is still correct.
          </p>
        ))}

      <Card>
        <CardContent>
          <dl className="grid gap-4 text-sm sm:grid-cols-3">
            <Detail label="Type">{SOURCE_TYPE_LABELS[document.source_type]}</Detail>
            <Detail label="Chunks">{document.chunk_count}</Detail>
            <Detail label="Added">{formatDate(document.created_at)}</Detail>
            {document.content_updated_at && (
              <Detail label="Content updated">{formatDate(document.content_updated_at)}</Detail>
            )}
            {document.last_checked_at && (
              <Detail label="Last checked for changes">
                {formatDate(document.last_checked_at)}
              </Detail>
            )}
            {document.source_url ? (
              <Detail label="Source">
                <a
                  href={document.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="break-all underline"
                >
                  {document.source_url}
                </a>
              </Detail>
            ) : (
              <Detail label="File">
                {document.filename} · {formatBytes(document.size_bytes)}
              </Detail>
            )}
          </dl>
        </CardContent>
      </Card>

      {document.status === "ready" && (
        <Card>
          <CardHeader>
            <CardTitle>Chunks</CardTitle>
            <CardDescription>
              The pieces your assistant searches. Each answer cites the chunks it used.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {chunks.isPending && <p className="text-sm text-muted-foreground">Loading chunks…</p>}
            {chunks.isError && <p className="text-sm text-destructive">Could not load chunks.</p>}
            {chunks.data && (
              <ol className="grid gap-3">
                {chunks.data.map((chunk) => (
                  <li key={chunk.id} className="rounded-lg border p-3">
                    <p className="mb-2 text-xs text-muted-foreground">
                      #{chunk.chunk_index + 1}
                      {chunk.page_number !== null && ` · Page ${chunk.page_number}`}
                      {chunk.heading && ` · ${chunk.heading}`} · ~{chunk.token_count} tokens
                    </p>
                    <p className="text-sm whitespace-pre-wrap">{chunk.content}</p>
                  </li>
                ))}
              </ol>
            )}
            {chunks.data && document.chunk_count > chunks.data.length && (
              <p className="mt-3 text-xs text-muted-foreground">
                Showing the first {chunks.data.length} of {document.chunk_count} chunks.
              </p>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 font-medium">{children}</dd>
    </div>
  );
}