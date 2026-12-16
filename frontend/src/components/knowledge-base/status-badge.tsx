import { Loader2Icon } from "lucide-react";

import { isInProgress, STATUS_LABELS } from "@/lib/documents";
import { cn } from "@/lib/utils";
import type { DocumentStatus } from "@/types/api";

const STATUS_STYLES: Record<DocumentStatus, string> = {
  pending: "bg-muted text-muted-foreground",
  processing: "bg-blue-500/10 text-blue-700 dark:text-blue-400",
  ready: "bg-emerald-500/10 text-emerald-700 dark:text-emerald-400",
  failed: "bg-destructive/10 text-destructive",
  duplicate: "bg-amber-500/10 text-amber-700 dark:text-amber-400",
};

export function StatusBadge({ status }: { status: DocumentStatus }) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium",
        STATUS_STYLES[status],
      )}
    >
      {isInProgress(status) && <Loader2Icon className="size-3 animate-spin" aria-hidden />}
      {STATUS_LABELS[status]}
    </span>
  );
}