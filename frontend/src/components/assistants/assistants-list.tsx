"use client";

import { ChevronRightIcon, PlusIcon } from "lucide-react";
import Link from "next/link";

import { AssistantAvatar } from "@/components/assistants/assistant-avatar";
import { PageHeader } from "@/components/dashboard/page-header";
import { useCurrentOrg } from "@/components/org/org-provider";
import { LinkButton } from "@/components/ui/button";
import { useAssistants } from "@/hooks/use-assistants";
import { TONES } from "@/lib/assistants";
import { hasRoleAtLeast } from "@/lib/roles";

export function AssistantsList() {
  const { currentOrg } = useCurrentOrg();
  const assistants = useAssistants(currentOrg.id);
  const canEdit = hasRoleAtLeast(currentOrg.role, "admin");

  return (
    <>
      <PageHeader
        title="Assistants"
        description="Each assistant answers from the same knowledge base, with its own name, voice and look."
      >
        {canEdit && (
          <LinkButton href="/assistants/new">
            <PlusIcon />
            New assistant
          </LinkButton>
        )}
      </PageHeader>

      {assistants.isPending ? (
        <p className="text-sm text-muted-foreground">Loading assistants…</p>
      ) : assistants.isError ? (
        <p className="text-sm text-destructive" role="alert">
          The assistants couldn&apos;t be loaded. Refresh the page to try again.
        </p>
      ) : (
        <ul className="divide-y overflow-hidden rounded-xl border">
          {assistants.data.map((assistant) => (
            <li key={assistant.id}>
              <Link
                href={`/assistants/${assistant.id}`}
                className="flex items-center gap-4 px-4 py-3.5 outline-none transition-colors hover:bg-muted/50 focus-visible:bg-muted/50"
              >
                <AssistantAvatar avatar={assistant.avatar} color={assistant.theme_color} />
                <div className="min-w-0 flex-1">
                  <p className="flex items-center gap-2 font-medium">
                    {assistant.name}
                    {assistant.is_default && (
                      <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
                        Default
                      </span>
                    )}
                  </p>
                  <p className="truncate text-sm text-muted-foreground">
                    {TONES.find((tone) => tone.value === assistant.tone)?.label} tone. “
                    {assistant.welcome_message}”
                  </p>
                </div>
                <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {!canEdit && (
        <p className="mt-4 text-sm text-muted-foreground">Only admins can create or change assistants.</p>
      )}
    </>
  );
}
