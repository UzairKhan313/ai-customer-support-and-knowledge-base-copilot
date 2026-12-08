import type { FieldValues, Path, UseFormSetError } from "react-hook-form";

import { ApiError } from "@/lib/api";

type ValidationIssue = { loc: (string | number)[]; msg: string };

/**
 * If `error` is a FastAPI 422, show each message under its form field.
 * Returns true if it handled the error.
 */
export function applyServerValidationErrors<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fieldMap: Record<string, Path<T>> = {}, // backend name → form name, e.g. full_name → fullName
): boolean {
  if (!(error instanceof ApiError) || error.status !== 422) return false;

  const detail = (error.data as { detail?: unknown })?.detail;
  if (!Array.isArray(detail)) return false;

  for (const issue of detail as ValidationIssue[]) {
    const backendField = String(issue.loc.at(-1));
    const formField = fieldMap[backendField] ?? (backendField as Path<T>);
    setError(formField, { type: "server", message: issue.msg });
  }
  return true;
}
