"use client";

import { DownloadIcon, UploadIcon } from "lucide-react";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useImportQuestions } from "@/hooks/use-evaluation";
import { ApiError } from "@/lib/api";
import type { ImportProblems } from "@/types/api";

const TEMPLATE = [
  "question,expected_answer,relevant_documents",
  '"How long do I have to return a laptop?","30 days from delivery, if unused.",Return Policy',
  '"Do you ship to Canada?","Yes, in 5 to 7 business days.",Shipping; FAQ',
].join("\n");
const TEMPLATE_HREF = `data:text/csv;charset=utf-8,${encodeURIComponent(TEMPLATE)}`;

/** Add many questions at once from a spreadsheet (saved as CSV). */
export function CsvImport({ orgId, datasetId }: { orgId: string; datasetId: string }) {
  const input = useRef<HTMLInputElement>(null);
  const upload = useImportQuestions(orgId, datasetId);
  const [problems, setProblems] = useState<ImportProblems | null>(null);

  function importFile(file: File | undefined) {
    if (!file) return;
    setProblems(null);
    upload.mutate(file, {
      onSuccess: ({ imported }) =>
        toast.success(`${imported} question${imported === 1 ? "" : "s"} imported`),
      onError: (error) => {
        const detail = error instanceof ApiError ? (error.data as { detail?: unknown })?.detail : null;
        if (detail && typeof detail === "object" && "problems" in detail) {
          setProblems(detail as ImportProblems); // row by row: what to fix in the file
        } else {
          toast.error(error instanceof ApiError ? error.message : "The file couldn't be imported");
        }
      },
      onSettled: () => {
        if (input.current) input.current.value = ""; // the same file can be picked again
      },
    });
  }

  return (
    <div className="grid gap-3 text-sm">
      <p className="text-muted-foreground">
        One question per row with the columns <code className="font-mono text-xs">question</code>,{" "}
        <code className="font-mono text-xs">expected_answer</code> and, optionally,{" "}
        <code className="font-mono text-xs">relevant_documents</code>: document titles separated by
        &nbsp;<code className="font-mono text-xs">;</code>. If any row has a problem, nothing is imported.
      </p>
      <div className="flex flex-wrap gap-2">
        <input
          ref={input}
          type="file"
          accept=".csv,text/csv"
          className="sr-only"
          tabIndex={-1}
          aria-hidden
          onChange={(event) => importFile(event.target.files?.[0])}
        />
        <Button variant="outline" onPress={() => input.current?.click()} isDisabled={upload.isPending}>
          <UploadIcon />
          {upload.isPending ? "Importing…" : "Choose CSV file"}
        </Button>
        <a
          href={TEMPLATE_HREF}
          download="evaluation-questions.csv"
          className="inline-flex items-center gap-1.5 rounded-lg px-2.5 text-sm text-muted-foreground outline-none hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <DownloadIcon className="size-4" aria-hidden />
          Download a template
        </a>
      </div>
      {problems && (
        <div role="alert" className="rounded-lg border border-destructive/30 bg-destructive/5 p-3">
          <p className="font-medium text-destructive">{problems.message}</p>
          <ul className="mt-2 grid gap-1 text-xs">
            {problems.problems.map((problem, index) => (
              <li key={index}>
                <span className="font-medium">Row {problem.row}:</span> {problem.message}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
