"use client";

import { UploadIcon } from "lucide-react";
import { useState } from "react";
import { DropZone, FileTrigger, isFileDropItem, Text } from "react-aria-components";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { useUploadDocument } from "@/hooks/use-documents";
import { ApiError } from "@/lib/api";
import { ACCEPTED_EXTENSIONS, MAX_UPLOAD_MB, validateFile } from "@/lib/documents";
import { cn } from "@/lib/utils";

export function UploadDropzone({ orgId }: { orgId: string }) {
  const upload = useUploadDocument(orgId);
  const [remaining, setRemaining] = useState(0); // files still uploading

  async function uploadFiles(files: File[]) {
    const valid = files.filter((file) => {
      const problem = validateFile(file);
      if (problem) toast.error(problem);
      return !problem;
    });

    setRemaining(valid.length);
    // One at a time: simple, and the server isn't hit with 20 uploads at once
    for (const file of valid) {
      try {
        await upload.mutateAsync(file);
        toast.success(`${file.name} uploaded, processing…`);
      } catch (error) {
        toast.error(error instanceof ApiError ? error.message : `Could not upload ${file.name}`);
      }
      setRemaining((count) => count - 1);
    }
  }

  const isUploading = remaining > 0;

  return (
    <DropZone
      aria-label="Upload documents"
      isDisabled={isUploading}
      getDropOperation={() => "copy"}
      onDrop={async (event) => {
        const files = await Promise.all(
          event.items.filter(isFileDropItem).map((item) => item.getFile()),
        );
        await uploadFiles(files);
      }}
      className={({ isDropTarget, isFocusVisible }) =>
        cn(
          "flex flex-col items-center justify-center gap-3 rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors",
          isDropTarget && "border-primary bg-primary/5",
          isFocusVisible && "ring-3 ring-ring/50",
        )
      }
    >
      <div className="flex size-10 items-center justify-center rounded-full bg-muted">
        <UploadIcon className="size-5 text-muted-foreground" />
      </div>
      <div className="grid gap-1">
        <Text slot="label" className="text-sm font-medium">
          {isUploading ? `Uploading… ${remaining} left` : "Drag and drop files here"}
        </Text>
        <p className="text-xs text-muted-foreground">
          PDF, Word (.docx) or text files, up to {MAX_UPLOAD_MB} MB each
        </p>
      </div>
      <FileTrigger
        allowsMultiple
        acceptedFileTypes={ACCEPTED_EXTENSIONS}
        onSelect={(fileList) => fileList && uploadFiles(Array.from(fileList))}
      >
        <Button variant="outline" isDisabled={isUploading}>
          Choose files
        </Button>
      </FileTrigger>
    </DropZone>
  );
}