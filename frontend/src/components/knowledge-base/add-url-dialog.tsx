"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { GlobeIcon } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Dialog, DialogTrigger, Heading, Modal, ModalOverlay } from "react-aria-components";
import { toast } from "sonner";

import { FormField } from "@/components/shared/form-field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useAddUrlDocument } from "@/hooks/use-documents";
import { ApiError } from "@/lib/api";
import { applyServerValidationErrors } from "@/lib/form-errors";
import { type UrlDocumentValues, urlDocumentSchema } from "@/lib/validations/document";

export function AddUrlDialog({ orgId }: { orgId: string }) {
  const [isOpen, setIsOpen] = useState(false);
  const addUrl = useAddUrlDocument(orgId);

  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<UrlDocumentValues>({
    resolver: zodResolver(urlDocumentSchema),
    defaultValues: { url: "", title: "" },
  });

  function handleOpenChange(open: boolean) {
    setIsOpen(open);
    if (!open) reset(); // start fresh next time
  }

  const onSubmit = handleSubmit(async ({ url, title }) => {
    try {
      await addUrl.mutateAsync({ url, title: title || undefined });
      toast.success("Web page added, fetching…");
      handleOpenChange(false);
    } catch (error) {
      if (applyServerValidationErrors(error, setError)) return;
      if (error instanceof ApiError && error.status === 400) {
        setError("url", { message: error.message }); // e.g. private address
        return;
      }
      toast.error("Could not add this web page");
    }
  });

  return (
    <DialogTrigger isOpen={isOpen} onOpenChange={handleOpenChange}>
      <Button>
        <GlobeIcon />
        Add web page
      </Button>
      <ModalOverlay
        isDismissable
        className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      >
        <Modal className="w-full max-w-md rounded-xl bg-background p-6 shadow-lg ring-1 ring-foreground/10">
          <Dialog className="outline-none">
            <Heading slot="title" className="text-lg font-semibold">
              Add a web page
            </Heading>
            <p className="mt-1 text-sm text-muted-foreground">
              We keep the page&apos;s main text and check it regularly for changes. Use it for
              help-center or FAQ pages.
            </p>

            <form onSubmit={onSubmit} noValidate className="mt-5 grid gap-4">
              <FormField id="url" label="Page URL" error={errors.url?.message}>
                <Input
                  id="url"
                  type="url"
                  autoFocus
                  placeholder="https://example.com/help/returns"
                  aria-invalid={!!errors.url}
                  aria-describedby={errors.url ? "url-error" : undefined}
                  {...register("url")}
                />
              </FormField>
              <FormField id="title" label="Title (optional)" error={errors.title?.message}>
                <Input
                  id="title"
                  placeholder="Taken from the page if left empty"
                  aria-invalid={!!errors.title}
                  {...register("title")}
                />
              </FormField>
              <div className="flex justify-end gap-2">
                <Button variant="outline" onPress={() => handleOpenChange(false)}>
                  Cancel
                </Button>
                <Button type="submit" isDisabled={isSubmitting}>
                  {isSubmitting ? "Adding…" : "Add page"}
                </Button>
              </div>
            </form>
          </Dialog>
        </Modal>
      </ModalOverlay>
    </DialogTrigger>
  );
}