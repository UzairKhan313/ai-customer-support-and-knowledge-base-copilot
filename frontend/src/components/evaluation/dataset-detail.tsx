"use client";

import { ArrowLeftIcon, FileTextIcon, PencilIcon, Trash2Icon } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { CsvImport } from "@/components/evaluation/csv-import";
import { DatasetForm } from "@/components/evaluation/dataset-form";
import { EvalRuns } from "@/components/evaluation/eval-runs";
import { Experiments } from "@/components/evaluation/experiments";
import { QuestionForm } from "@/components/evaluation/question-form";
import { RetrievalCheck } from "@/components/evaluation/retrieval-check";
import { useCurrentOrg } from "@/components/org/org-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useDocuments } from "@/hooks/use-documents";
import {
  useDataset,
  useDeleteDataset,
  useDeleteQuestion,
  useQuestions,
  useSaveQuestion,
  useUpdateDataset,
} from "@/hooks/use-evaluation";
import { ApiError } from "@/lib/api";
import { hasRoleAtLeast } from "@/lib/roles";
import type { EvalQuestion, KnowledgeDocument } from "@/types/api";

const RECOMMENDED_QUESTIONS = 20;

export function DatasetDetail({ datasetId }: { datasetId: string }) {
  const router = useRouter();
  const { currentOrg } = useCurrentOrg();
  const orgId = currentOrg.id;
  const canEdit = hasRoleAtLeast(currentOrg.role, "admin");
  const dataset = useDataset(orgId, datasetId);
  const questions = useQuestions(orgId, datasetId);
  const documents = useDocuments(orgId);
  const update = useUpdateDataset(orgId, datasetId);
  const remove = useDeleteDataset(orgId);
  const save = useSaveQuestion(orgId, datasetId);
  const [renaming, setRenaming] = useState(false);

  const backLink = (
    <Link
      href="/evaluation"
      className="mb-4 inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"
    >
      <ArrowLeftIcon className="size-4" />
      Evaluation
    </Link>
  );

  if (dataset.isPending) return <p className="text-sm text-muted-foreground">Loading dataset…</p>;
  if (dataset.isError) {
    const notFound = dataset.error instanceof ApiError && dataset.error.status === 404;
    return (
      <div>
        {backLink}
        <p className="text-sm text-destructive">
          {notFound ? "This dataset doesn't exist in this workspace." : "Could not load it."}
        </p>
      </div>
    );
  }

  const { name, description, question_count: count } = dataset.data;
  // Documents still being processed can be chosen too: the answer may be in them
  const allDocuments = documents.data ?? [];

  function deleteDataset() {
    if (!window.confirm(`Delete "${name}" and its ${count} questions? This can't be undone.`)) return;
    remove.mutate(datasetId, {
      onSuccess: () => {
        toast.success(`"${name}" was deleted`);
        router.push("/evaluation");
      },
      onError: (error) =>
        toast.error(error instanceof ApiError ? error.message : "The dataset couldn't be deleted"),
    });
  }

  return (
    <div className="max-w-4xl">
      {backLink}
      {renaming ? (
        <Card className="mb-8">
          <CardContent>
            <DatasetForm
              initial={{ name, description: description ?? "" }}
              submitLabel="Save"
              onCancel={() => setRenaming(false)}
              onSubmit={async (values) => {
                await update.mutateAsync(values);
                setRenaming(false);
              }}
            />
          </CardContent>
        </Card>
      ) : (
        <div className="mb-8 flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <h1 className="text-2xl font-bold tracking-tight break-words">{name}</h1>
            {description && <p className="mt-1 text-sm text-muted-foreground">{description}</p>}
            <p className="mt-2 text-sm">
              <span className="font-medium tabular-nums">{count}</span>
              <span className="text-muted-foreground">
                {" "}
                question{count === 1 ? "" : "s"}
                {count < RECOMMENDED_QUESTIONS &&
                  ` · add ${RECOMMENDED_QUESTIONS - count} more for reliable scores`}
              </span>
            </p>
          </div>
          {canEdit && (
            <div className="flex gap-1">
              <Button variant="outline" size="sm" onPress={() => setRenaming(true)}>
                <PencilIcon /> Rename
              </Button>
              <Button variant="destructive" size="sm" onPress={deleteDataset} isDisabled={remove.isPending}>
                <Trash2Icon /> Delete
              </Button>
            </div>
          )}
        </div>
      )}

      <div className="grid gap-6">
        <Card>
          <CardHeader>
            <CardTitle>Questions</CardTitle>
          </CardHeader>
          <CardContent>
            {questions.isPending && <p className="text-sm text-muted-foreground">Loading questions…</p>}
            {questions.isError && <p className="text-sm text-destructive">Could not load the questions.</p>}
            {questions.data?.length === 0 && (
              <p className="py-6 text-center text-sm text-muted-foreground">
                No questions yet. {canEdit && "Add them below, one by one or from a CSV file."}
              </p>
            )}
            {questions.data && questions.data.length > 0 && (
              <ol className="divide-y">
                {questions.data.map((item, index) => (
                  <QuestionRow
                    key={item.id}
                    number={index + 1}
                    item={item}
                    documents={allDocuments}
                    orgId={orgId}
                    datasetId={datasetId}
                    canEdit={canEdit}
                  />
                ))}
              </ol>
            )}
          </CardContent>
        </Card>

        {count > 0 && <RetrievalCheck orgId={orgId} datasetId={datasetId} />}
        {count > 0 && (
          <EvalRuns orgId={orgId} datasetId={datasetId} questionCount={count} canEdit={canEdit} />
        )}
        {count > 0 && (
          <Experiments orgId={orgId} datasetId={datasetId} questionCount={count} canEdit={canEdit} />
        )}

        {canEdit && (
          <>
            <Card>
              <CardHeader>
                <CardTitle>Add a question</CardTitle>
                <CardDescription>
                  Write it the way a customer would ask, and the answer your documents give.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <QuestionForm
                  idPrefix="new"
                  documents={allDocuments}
                  submitLabel="Add question"
                  onSubmit={async (values) => {
                    await save.mutateAsync({ values });
                    toast.success("Question added");
                  }}
                />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>Import from a CSV file</CardTitle>
              </CardHeader>
              <CardContent>
                <CsvImport orgId={orgId} datasetId={datasetId} />
              </CardContent>
            </Card>
          </>
        )}
      </div>
    </div>
  );
}

function QuestionRow({
  number,
  item,
  documents,
  orgId,
  datasetId,
  canEdit,
}: {
  number: number;
  item: EvalQuestion;
  documents: KnowledgeDocument[];
  orgId: string;
  datasetId: string;
  canEdit: boolean;
}) {
  const [editing, setEditing] = useState(false);
  const save = useSaveQuestion(orgId, datasetId);
  const remove = useDeleteQuestion(orgId, datasetId);
  const titles = new Map(documents.map((document) => [document.id, document.title]));

  if (editing) {
    return (
      <li className="py-4">
        <QuestionForm
          idPrefix={item.id}
          initial={item}
          documents={documents}
          submitLabel="Save"
          onCancel={() => setEditing(false)}
          onSubmit={async (values) => {
            await save.mutateAsync({ id: item.id, values });
            setEditing(false);
          }}
        />
      </li>
    );
  }

  function deleteQuestion() {
    if (!window.confirm("Delete this question?")) return;
    remove.mutate(item.id, {
      onError: (error) =>
        toast.error(error instanceof ApiError ? error.message : "The question couldn't be deleted"),
    });
  }

  return (
    <li className="flex gap-4 py-3">
      <span className="w-6 shrink-0 pt-0.5 text-right text-sm text-muted-foreground tabular-nums">
        {number}.
      </span>
      <div className="min-w-0 flex-1">
        <p className="font-medium break-words">{item.question}</p>
        <p className="mt-0.5 text-sm break-words text-muted-foreground">{item.expected_answer}</p>
        {item.relevant_document_ids.length > 0 && (
          <ul className="mt-2 flex flex-wrap gap-1.5" aria-label="Documents with the answer">
            {item.relevant_document_ids.map((id) => (
              <li
                key={id}
                className="inline-flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 text-xs"
              >
                <FileTextIcon className="size-3 text-muted-foreground" aria-hidden />
                {titles.get(id) ?? <span className="italic text-muted-foreground">Deleted document</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
      {canEdit && (
        <div className="flex shrink-0 items-start gap-1">
          <Button variant="ghost" size="icon-sm" aria-label="Edit question" onPress={() => setEditing(true)}>
            <PencilIcon />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            aria-label="Delete question"
            onPress={deleteQuestion}
            isDisabled={remove.isPending}
          >
            <Trash2Icon />
          </Button>
        </div>
      )}
    </li>
  );
}
