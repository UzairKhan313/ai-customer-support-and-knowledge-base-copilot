"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useRenameOrganization } from "@/hooks/use-organizations";
import { ApiError } from "@/lib/api";
import { applyServerValidationErrors } from "@/lib/form-errors";
import { type OrgNameValues, orgNameSchema } from "@/lib/validations/org";
import type { Organization } from "@/types/api";

export function RenameOrgForm({ org }: { org: Organization }) {
  const rename = useRenameOrganization(org.id);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<OrgNameValues>({
    resolver: zodResolver(orgNameSchema),
    defaultValues: { name: org.name },
  });

  const onSubmit = handleSubmit(async ({ name }) => {
    try {
      await rename.mutateAsync(name);
      toast.success("Workspace renamed");
    } catch (error) {
      if (applyServerValidationErrors(error, setError)) return;
      toast.error(error instanceof ApiError ? error.message : "Could not rename the workspace");
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-wrap items-start gap-2">
      <div className="grid min-w-56 flex-1 gap-1">
        <Input aria-label="Workspace name" aria-invalid={!!errors.name} {...register("name")} />
        {errors.name && (
          <p role="alert" className="text-sm text-destructive">
            {errors.name.message}
          </p>
        )}
      </div>
      <Button type="submit" variant="outline" isDisabled={isSubmitting || !isDirty}>
        {isSubmitting ? "Saving…" : "Save"}
      </Button>
    </form>
  );
}
