"use client";

import { SquarePenIcon } from "lucide-react";
import Link from "next/link";

import { LinkButton } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { Conversation } from "@/types/api";

const DAY = 24 * 60 * 60 * 1000;

function groupLabel(iso: string, now: Date): string {
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime();
  const time = new Date(iso).getTime();
  if (time >= startOfToday) return "Today";
  if (time >= startOfToday - DAY) return "Yesterday";
  if (time >= startOfToday - 6 * DAY) return "Previous 7 days";
  return "Older";
}

/** Conversations grouped by last activity (the API already sorts newest first). */
function groupConversations(conversations: Conversation[]) {
  const now = new Date();
  const groups: { label: string; items: Conversation[] }[] = [];
  for (const conversation of conversations) {
    const label = groupLabel(conversation.last_message_at, now);
    const group = groups.at(-1);
    if (group?.label === label) group.items.push(conversation);
    else groups.push({ label, items: [conversation] });
  }
  return groups;
}

export function ConversationRail({
  conversations,
  activeId,
  isLoading,
  isError,
}: {
  conversations: Conversation[] | undefined;
  activeId: string | null;
  isLoading: boolean;
  isError: boolean;
}) {
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="p-3">
        <LinkButton href="/chat" variant="outline" className="w-full justify-start bg-background">
          <SquarePenIcon />
          New chat
        </LinkButton>
      </div>
      <nav aria-label="Conversations" className="min-h-0 flex-1 overflow-y-auto px-3 pb-4">
        {isLoading && <p className="px-2 py-1 text-xs text-muted-foreground">Loading conversations…</p>}
        {isError && <p className="px-2 py-1 text-xs text-destructive">Couldn&apos;t load conversations.</p>}
        {conversations?.length === 0 && (
          <p className="px-2 py-1 text-xs leading-relaxed text-muted-foreground">
            No conversations yet. Your questions will be listed here.
          </p>
        )}
        {conversations &&
          groupConversations(conversations).map((group) => (
            <section key={group.label} className="mt-3 first:mt-0">
              <h2 className="px-2 pb-1 text-xs font-medium text-muted-foreground">{group.label}</h2>
              <ul className="grid min-w-0 grid-cols-1 gap-px">
                {group.items.map((conversation) => {
                  const active = conversation.id === activeId;
                  return (
                    <li key={conversation.id} className="min-w-0">
                      <Link
                        href={`/chat/${conversation.id}`}
                        aria-current={active ? "page" : undefined}
                        title={conversation.title}
                        className={cn(
                          "block truncate rounded-md px-2 py-1.5 text-sm text-foreground/75 transition-colors hover:bg-muted hover:text-foreground",
                          active && "bg-muted font-medium text-foreground",
                        )}
                      >
                        {conversation.title}
                      </Link>
                    </li>
                  );
                })}
              </ul>
            </section>
          ))}
      </nav>
    </div>
  );
}
