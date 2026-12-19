"use client";

import { ChevronRightIcon, GlobeIcon, TriangleAlertIcon } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { Pager } from "@/components/analytics/pager";
import { PageHeader } from "@/components/dashboard/page-header";
import { useCurrentOrg } from "@/components/org/org-provider";
import { Card, CardContent } from "@/components/ui/card";
import { CONVERSATIONS_PAGE_SIZE, useBrowseConversations } from "@/hooks/use-analytics";
import { formatWhen } from "@/lib/analytics";
import { cn } from "@/lib/utils";

/** M52: what website visitors asked, and how the assistant answered. Read-only. */
export function ConversationsBrowser() {
  const { currentOrg } = useCurrentOrg();
  const [unansweredOnly, setUnansweredOnly] = useState(false);
  const [page, setPage] = useState(0);
  const query = useBrowseConversations(currentOrg.id, unansweredOnly, page);
  const data = query.data;

  function filter(next: boolean) {
    setUnansweredOnly(next);
    setPage(0);
  }

  return (
    <>
      <PageHeader
        title="Conversations"
        description="Chats from your website widget. Your team's own test chats stay in Chat."
      >
        <div className="inline-flex rounded-lg border p-0.5" role="group" aria-label="Show">
          {[
            { value: false, label: "All" },
            { value: true, label: "With unanswered questions" },
          ].map((option) => (
            <button
              key={option.label}
              type="button"
              aria-pressed={unansweredOnly === option.value}
              onClick={() => filter(option.value)}
              className={cn(
                "rounded-md px-2.5 py-1 text-xs font-medium text-muted-foreground outline-none transition-colors hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50",
                unansweredOnly === option.value && "bg-muted text-foreground",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>
      </PageHeader>

      <Card>
        <CardContent>
          {query.isPending && <p className="text-sm text-muted-foreground">Loading conversations…</p>}
          {query.isError && <p className="text-sm text-destructive">Could not load conversations.</p>}
          {data?.total === 0 && (
            <div className="flex flex-col items-center gap-2 py-12 text-center">
              <GlobeIcon className="size-6 text-muted-foreground" aria-hidden />
              <p className="font-medium">
                {unansweredOnly ? "No conversations with unanswered questions" : "No website conversations yet"}
              </p>
              {!unansweredOnly && (
                <p className="max-w-sm text-sm text-muted-foreground">
                  They appear here once visitors use the chat on your website.{" "}
                  <Link href="/assistants" className="font-medium text-foreground underline-offset-4 hover:underline">
                    Install the widget
                  </Link>
                </p>
              )}
            </div>
          )}
          {data && data.total > 0 && (
            <>
              <ul className="-my-2 divide-y">
                {data.items.map((conversation) => (
                  <li key={conversation.id}>
                    <Link
                      href={`/conversations/${conversation.id}`}
                      className="group flex items-center gap-4 rounded-md py-3 outline-none focus-visible:ring-3 focus-visible:ring-ring/50"
                    >
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-medium group-hover:underline">{conversation.title}</p>
                        <p className="mt-0.5 text-xs text-muted-foreground">
                          {conversation.questions} question{conversation.questions === 1 ? "" : "s"}
                          {conversation.assistant_name && ` · ${conversation.assistant_name}`}
                          {" · "}
                          <time dateTime={conversation.last_message_at}>
                            {formatWhen(conversation.last_message_at)}
                          </time>
                        </p>
                      </div>
                      {conversation.unanswered > 0 && (
                        <span className="rounded-md bg-muted px-1.5 py-0.5 text-xs font-medium whitespace-nowrap">
                          {conversation.unanswered} unanswered
                        </span>
                      )}
                      {conversation.unsupported > 0 && (
                        <span
                          className="inline-flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 text-xs font-medium whitespace-nowrap"
                          title="Answers a check found claims in that your documents don't support"
                        >
                          <TriangleAlertIcon className="size-3 text-amber-600 dark:text-amber-400" aria-hidden />
                          {conversation.unsupported} possibly unsupported
                        </span>
                      )}
                      <ChevronRightIcon className="size-4 shrink-0 text-muted-foreground" aria-hidden />
                    </Link>
                  </li>
                ))}
              </ul>
              <Pager
                page={page}
                pageSize={CONVERSATIONS_PAGE_SIZE}
                total={data.total}
                onPage={setPage}
                noun="conversations"
              />
            </>
          )}
        </CardContent>
      </Card>
    </>
  );
}
