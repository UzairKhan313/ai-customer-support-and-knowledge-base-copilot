"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useCreateOrganization } from "@/hooks/use-organizations";
import { applyServerValidationErrors } from "@/lib/form-errors";
import { type OrgNameValues, orgNameSchema } from "@/lib/validations/org";
import type { Organization } from "@/types/api";

export function CreateOrgForm({ onCreated }: { onCreated: (org: Organization) => void }) {
  const createOrg = useCreateOrganization();
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<OrgNameValues>({ resolver: zodResolver(orgNameSchema), defaultValues: { name: "" } });

  const onSubmit = handleSubmit(async ({ name }) => {
    try {
      const org = await createOrg.mutateAsync(name);
      reset();
      onCreated(org);
    } catch (error) {
      if (applyServerValidationErrors(error, setError)) return;
      toast.error("Could not create the workspace. Please try again.");
    }
  });

  return (
    <form onSubmit={onSubmit} noValidate className="flex flex-wrap items-start gap-2">
      <div className="grid min-w-56 flex-1 gap-1">
        <Input
          aria-label="Workspace name"
          placeholder="e.g. TechStore"
          aria-invalid={!!errors.name}
          {...register("name")}
        />
        {errors.name && (
          <p role="alert" className="text-sm text-destructive">
            {errors.name.message}
          </p>
        )}
      </div>
      <Button type="submit" isDisabled={isSubmitting}>
        {isSubmitting ? "Creating…" : "Create workspace"}
      </Button>
    </form>
  );
}
