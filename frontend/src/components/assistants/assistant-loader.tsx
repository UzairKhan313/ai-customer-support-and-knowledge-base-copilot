"use client";

import { ArrowLeftIcon } from "lucide-react";
import type { ReactNode } from "react";

import { useCurrentOrg } from "@/components/org/org-provider";
import { LinkButton } from "@/components/ui/button";
import { useAssistant } from "@/hooks/use-assistants";
import { ApiError } from "@/lib/api";
import type { Assistant } from "@/types/api";

/** Loads one assistant for its pages; shows loading / not found / error states. */
export function AssistantLoader({
  assistantId,
  children,
}: {
  assistantId: string;
  children: (assistant: Assistant) => ReactNode;
}) {
  const { currentOrg } = useCurrentOrg();
  const assistant = useAssistant(currentOrg.id, assistantId);

  if (assistant.isPending) {
    return <p className="text-sm text-muted-foreground">Loading the assistant…</p>;
  }
  if (assistant.isError) {
    const missing = assistant.error instanceof ApiError && assistant.error.status === 404;
    return (
      <div className="grid justify-items-start gap-3">
        <p className="text-sm" role="alert">
          {missing
            ? "This assistant doesn't exist in this workspace. It may have been deleted."
            : "The assistant couldn't be loaded. Refresh the page to try again."}
        </p>
        <LinkButton href="/assistants" variant="outline">
          <ArrowLeftIcon />
          All assistants
        </LinkButton>
      </div>
    );
  }
  return children(assistant.data);
}
