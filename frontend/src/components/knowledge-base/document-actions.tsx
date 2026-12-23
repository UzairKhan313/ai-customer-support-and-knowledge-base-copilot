"use client";

import { FileUpIcon, RefreshCwIcon, RotateCwIcon, Trash2Icon } from "lucide-react";
import { FileTrigger } from "react-aria-components";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  useDeleteDocument,
  useRefreshDocument,
  useReplaceDocument,
  useRetryDocument,
} from "@/hooks/use-documents";
import { ApiError } from "@/lib/api";
import { ACCEPTED_EXTENSIONS, canRetry, validateFile } from "@/lib/documents";
import type { KnowledgeDocument } from "@/types/api";

/** Retry, replace / refresh and delete buttons, shared by the table and the detail page. */
export function DocumentActions({
  orgId,
  document,
  onDeleted,
}: {
  orgId: string;
  document: KnowledgeDocument;
  onDeleted?: () => void;
}) {
  const retry = useRetryDocument(orgId);
  const replace = useReplaceDocument(orgId);
  const refresh = useRefreshDocument(orgId);
  const remove = useDeleteDocument(orgId);

  // mutate (not mutateAsync): nothing needs to await the result, so React Query's callbacks
  // handle success/failure and no try/catch is needed. Cache updates stay in the hooks.
  function handleRetry() {
    retry.mutate(document.id, {
      onSuccess: () => toast.success(`Processing "${document.title}" again`),
      onError: (error) =>
        toast.error(error instanceof ApiError ? error.message : "Could not retry this document"),
    });
  }

  function handleReplace(file: File | undefined) {
    if (!file) return;
    const problem = validateFile(file);
    if (problem) {
      toast.error(problem);
      return;
    }
    replace.mutate(
      { documentId: document.id, file },
      {
        onSuccess: () =>
          toast.success(`Updating "${document.title}". The old version is used until it's ready.`),
        onError: (error) =>
          toast.error(error instanceof ApiError ? error.message : "Could not replace this document"),
      },
    );
  }

  function handleRefresh() {
    refresh.mutate(document.id, {
      onSuccess: () => toast.success(`Checking "${document.title}" for changes`),
      onError: (error) =>
        toast.error(error instanceof ApiError ? error.message : "Could not refresh this page"),
    });
  }

  function handleDelete() {
    if (!window.confirm(`Delete "${document.title}"? Your assistant will stop using it.`)) return;
    remove.mutate(document.id, {
      onSuccess: () => {
        toast.success(`"${document.title}" was deleted`);
        onDeleted?.();
      },
      onError: (error) =>
        toast.error(error instanceof ApiError ? error.message : "Could not delete this document"),
    });
  }

  return (
    <div className="flex items-center justify-end gap-1">
      {canRetry(document) && (
        <Button
          variant="ghost"
          size="icon-sm"
          aria-label={`Retry ${document.title}`}
          isDisabled={retry.isPending}
          onPress={handleRetry}
        >
          <RotateCwIcon />
        </Button>
      )}
      {document.status === "ready" &&
        (document.source_type === "url" ? (
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label={`Check ${document.title} for changes`}
            isDisabled={refresh.isPending || document.is_updating}
            onPress={handleRefresh}
          >
            <RefreshCwIcon />
          </Button>
        ) : (
          <FileTrigger
            acceptedFileTypes={ACCEPTED_EXTENSIONS}
            onSelect={(fileList) => handleReplace(fileList?.[0])}
          >
            <Button
              variant="ghost"
              size="icon-sm"
              aria-label={`Replace ${document.title} with a new version`}
              isDisabled={replace.isPending || document.is_updating}
            >
              <FileUpIcon />
            </Button>
          </FileTrigger>
        ))}
      <Button
        variant="ghost"
        size="icon-sm"
        aria-label={`Delete ${document.title}`}
        isDisabled={remove.isPending}
        onPress={handleDelete}
      >
        <Trash2Icon />
      </Button>
    </div>
  );
}
