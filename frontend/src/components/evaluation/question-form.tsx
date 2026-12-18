"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Controller, useForm } from "react-hook-form";

import { FormField } from "@/components/shared/form-field";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import { type QuestionValues, questionSchema } from "@/lib/validations/evaluation";
import type { KnowledgeDocument } from "@/types/api";

const EMPTY: QuestionValues = { question: "", expected_answer: "", relevant_document_ids: [] };

/** One test question: what is asked, the correct answer, and where that answer is written. */
export function QuestionForm({
  idPrefix,
  initial,
  documents,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  idPrefix: string; // several forms can be on the page: unique field ids
  initial?: QuestionValues;
  documents: KnowledgeDocument[];
  submitLabel: string;
  onSubmit: (values: QuestionValues) => Promise<unknown>;
  onCancel?: () => void;
}) {
  const {
    register,
    control,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<QuestionValues>({
    resolver: zodResolver(questionSchema),
    defaultValues: initial ?? EMPTY,
  });

  const submit = handleSubmit(async (values) => {
    try {
      await onSubmit(values);
      if (!initial) reset(EMPTY); // ready for the next question
    } catch (error) {
      setError("root", {
        message: error instanceof ApiError ? error.message : "The question couldn't be saved",
      });
    }
  });

  return (
    <form onSubmit={submit} className="grid gap-4" noValidate>
      <FormField id={`${idPrefix}-question`} label="Question" error={errors.question?.message}>
        <Textarea
          id={`${idPrefix}-question`}
          rows={2}
          placeholder="e.g. How long do I have to return a laptop?"
          aria-invalid={!!errors.question}
          {...register("question")}
        />
      </FormField>
      <FormField
        id={`${idPrefix}-answer`}
        label="Correct answer"
        error={errors.expected_answer?.message}
      >
        <Textarea
          id={`${idPrefix}-answer`}
          rows={2}
          placeholder="e.g. 30 days from delivery, if it's unused."
          aria-invalid={!!errors.expected_answer}
          {...register("expected_answer")}
        />
      </FormField>

      <fieldset className="grid gap-2">
        <legend className="mb-2 text-sm font-medium">
          Documents that contain the answer{" "}
          <span className="font-normal text-muted-foreground">(used to grade the search)</span>
        </legend>
        {documents.length === 0 ? (
          <p className="text-sm text-muted-foreground">No documents in the knowledge base yet.</p>
        ) : (
          <Controller
            control={control}
            name="relevant_document_ids"
            render={({ field }) => (
              <div className="grid max-h-44 gap-1 overflow-y-auto rounded-lg border p-2">
                {documents.map((document) => {
                  const checked = field.value.includes(document.id);
                  return (
                    <label
                      key={document.id}
                      className="flex cursor-pointer items-center gap-2 rounded-md px-1.5 py-1 text-sm hover:bg-muted"
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() =>
                          field.onChange(
                            checked
                              ? field.value.filter((id) => id !== document.id)
                              : [...field.value, document.id],
                          )
                        }
                        className="size-4 accent-foreground"
                      />
                      <span className="truncate">{document.title}</span>
                    </label>
                  );
                })}
              </div>
            )}
          />
        )}
        {errors.relevant_document_ids && (
          <p className="text-sm text-destructive" role="alert">
            {errors.relevant_document_ids.message}
          </p>
        )}
      </fieldset>

      {errors.root && (
        <p className="text-sm text-destructive" role="alert">
          {errors.root.message}
        </p>
      )}
      <div className="flex gap-2">
        <Button type="submit" isDisabled={isSubmitting}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button variant="ghost" onPress={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
}
