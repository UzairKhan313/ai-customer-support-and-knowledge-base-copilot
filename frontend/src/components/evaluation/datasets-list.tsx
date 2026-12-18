"use client";

import { ChevronRightIcon, FlaskConicalIcon, PlusIcon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/dashboard/page-header";
import { DatasetForm } from "@/components/evaluation/dataset-form";
import { useCurrentOrg } from "@/components/org/org-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useCreateDataset, useDatasets } from "@/hooks/use-evaluation";
import { hasRoleAtLeast } from "@/lib/roles";

/** M53: the test question sets that the evaluation runs (M54–M56) grade the assistant on. */
export function DatasetsList() {
  const router = useRouter();
  const { currentOrg } = useCurrentOrg();
  const datasets = useDatasets(currentOrg.id);
  const create = useCreateDataset(currentOrg.id);
  const canEdit = hasRoleAtLeast(currentOrg.role, "admin");
  const [creating, setCreating] = useState(false);

  return (
    <>
      <PageHeader
        title="Evaluation"
        description="Test questions with known answers, to measure how well your assistant finds and answers."
      >
        {canEdit && !creating && (
          <Button onPress={() => setCreating(true)}>
            <PlusIcon />
            New dataset
          </Button>
        )}
      </PageHeader>

      {creating && (
        <Card className="mb-6">
          <CardHeader>
            <CardTitle>New dataset</CardTitle>
            <CardDescription>You&apos;ll add the questions on the next page.</CardDescription>
          </CardHeader>
          <CardContent>
            <DatasetForm
              submitLabel="Create dataset"
              onCancel={() => setCreating(false)}
              onSubmit={async (values) => {
                const dataset = await create.mutateAsync(values);
                toast.success(`"${dataset.name}" was created`);
                router.push(`/evaluation/datasets/${dataset.id}`);
              }}
            />
          </CardContent>
        </Card>
      )}

      {datasets.isPending ? (
        <p className="text-sm text-muted-foreground">Loading datasets…</p>
      ) : datasets.isError ? (
        <p className="text-sm text-destructive" role="alert">
          The datasets couldn&apos;t be loaded. Refresh the page to try again.
        </p>
      ) : datasets.data.length === 0 ? (
        !creating && (
          <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed px-6 py-14 text-center">
            <FlaskConicalIcon className="size-8 text-muted-foreground" aria-hidden />
            <p className="font-medium">No datasets yet</p>
            <p className="max-w-md text-sm text-muted-foreground">
              A dataset is like an answer key: questions your customers ask, the correct answers,
              and the documents that contain them. Aim for 20 or more questions.
            </p>
            {canEdit && (
              <Button variant="outline" onPress={() => setCreating(true)}>
                <PlusIcon />
                Create your first dataset
              </Button>
            )}
          </div>
        )
      ) : (
        <ul className="divide-y overflow-hidden rounded-xl border">
          {datasets.data.map((dataset) => (
            <li key={dataset.id}>
              <Link
                href={`/evaluation/datasets/${dataset.id}`}
                className="flex items-center gap-4 px-4 py-3.5 outline-none transition-colors hover:bg-muted/50 focus-visible:bg-muted/50"
              >
                <div className="min-w-0 flex-1">
                  <p className="font-medium">{dataset.name}</p>
                  <p className="truncate text-sm text-muted-foreground">
                    {dataset.question_count} question{dataset.question_count === 1 ? "" : "s"}
                    {dataset.description && ` · ${dataset.description}`}
                  </p>
                </div>
                <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
