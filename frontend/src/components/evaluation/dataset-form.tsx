"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";

import { FormField } from "@/components/shared/form-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { ApiError } from "@/lib/api";
import { type DatasetValues, datasetSchema } from "@/lib/validations/evaluation";

/** Name + description: used to create a dataset and to rename it. */
export function DatasetForm({
  initial,
  submitLabel,
  onSubmit,
  onCancel,
}: {
  initial?: DatasetValues;
  submitLabel: string;
  onSubmit: (values: DatasetValues) => Promise<unknown>;
  onCancel: () => void;
}) {
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<DatasetValues>({
    resolver: zodResolver(datasetSchema),
    defaultValues: initial ?? { name: "", description: "" },
  });

  const submit = handleSubmit(async (values) => {
    try {
      await onSubmit(values);
    } catch (error) {
      // 409: the name is taken. Anything else: show it under the name too
      setError("name", {
        message: error instanceof ApiError ? error.message : "The dataset couldn't be saved",
      });
    }
  });

  return (
    <form onSubmit={submit} className="grid gap-4" noValidate>
      <FormField id="dataset-name" label="Name" error={errors.name?.message}>
        <Input
          id="dataset-name"
          placeholder="e.g. Returns and shipping"
          autoFocus
          aria-invalid={!!errors.name}
          {...register("name")}
        />
      </FormField>
      <FormField id="dataset-description" label="Description (optional)" error={errors.description?.message}>
        <Textarea
          id="dataset-description"
          rows={2}
          placeholder="What these questions test"
          aria-invalid={!!errors.description}
          {...register("description")}
        />
      </FormField>
      <div className="flex gap-2">
        <Button type="submit" isDisabled={isSubmitting}>
          {submitLabel}
        </Button>
        <Button variant="ghost" onPress={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
