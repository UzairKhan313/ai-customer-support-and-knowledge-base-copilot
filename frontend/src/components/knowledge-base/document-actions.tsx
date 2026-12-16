"use client";

import { RotateCwIcon, Trash2Icon } from "lucide-react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useDeleteDocument, useRetryDocument } from "@/hooks/use-documents";
import { ApiError } from "@/lib/api";
import { canRetry } from "@/lib/documents";
import type { KnowledgeDocument } from "@/types/api";

/** Retry + delete buttons, shared by the table and the detail page. */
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
