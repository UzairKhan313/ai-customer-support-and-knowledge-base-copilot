import type { DocumentSourceType, DocumentStatus, KnowledgeDocument } from "@/types/api";

// Same rules as the backend (document_service.ALLOWED_FILES, MAX_UPLOAD_SIZE_MB)
export const ACCEPTED_EXTENSIONS = [".pdf", ".docx", ".txt"];
export const MAX_UPLOAD_MB = 10;

export const SOURCE_TYPE_LABELS: Record<DocumentSourceType, string> = {
  pdf: "PDF",
  docx: "Word",
  txt: "Text",
  url: "Web page",
};

export const STATUS_LABELS: Record<DocumentStatus, string> = {
  pending: "Queued",
  processing: "Processing",
  ready: "Ready",
  failed: "Failed",
  duplicate: "Duplicate",
};

/** Still being worked on by the worker → keep polling. */
export function isInProgress(status: DocumentStatus): boolean {
  return status === "pending" || status === "processing";
}

/** The worker is busy with this document: processing it, or a new version of it (M62). */
export function isBusy(document: KnowledgeDocument): boolean {
  return isInProgress(document.status) || document.is_updating;
}

/** Can the user press "Retry"? Same rule as the backend's document_service.can_retry. */
export function canRetry(document: KnowledgeDocument): boolean {
  if (document.status === "failed" || document.status === "pending") return true;
  // A duplicate whose original was deleted (the link became null)
  return document.status === "duplicate" && document.duplicate_of_id === null;
}

/** Quick check before uploading. Returns an error message, or null if the file looks fine. */
export function validateFile(file: File): string | null {
  const name = file.name.toLowerCase();
  if (!ACCEPTED_EXTENSIONS.some((extension) => name.endsWith(extension))) {
    return `${file.name}: only PDF, Word (.docx) and text files are supported`;
  }
  if (file.size === 0) return `${file.name} is empty`;
  if (file.size > MAX_UPLOAD_MB * 1024 * 1024) {
    return `${file.name} is larger than ${MAX_UPLOAD_MB} MB`;
  }
  return null;
}

export function formatBytes(bytes: number | null): string {
  if (bytes === null) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatDate(iso: string): string {
  return new Date(iso).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
}