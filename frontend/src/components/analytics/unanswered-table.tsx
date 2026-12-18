"use client";

import { FilePlusIcon, MessageSquareTextIcon } from "lucide-react";
import { useState } from "react";

import { Pager } from "@/components/analytics/pager";
import { ReasonBadge } from "@/components/analytics/reason-badge";
import { NativeSelect } from "@/components/shared/native-select";
import { LinkButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { UNANSWERED_PAGE_SIZE, useUnanswered } from "@/hooks/use-analytics";
import { type AnalyticsFilters, formatWhen, REASONS } from "@/lib/analytics";
import type { UnansweredQuestion, UnansweredReason } from "@/types/api";

/** M52: the questions the assistant couldn't answer well: what the knowledge base is missing. */
export function UnansweredTable({ orgId, filters }: { orgId: string; filters: AnalyticsFilters }) {
  const [reason, setReason] = useState<UnansweredReason | null>(null);
  const [page, setPage] = useState(0);
  // A new period or reason starts again at the first page
  const [shownFor, setShownFor] = useState({ filters, reason });
  if (shownFor.filters !== filters || shownFor.reason !== reason) {
    setShownFor({ filters, reason });
    setPage(0);
  }
  const query = useUnanswered(orgId, filters, reason, page);
  const data = query.data;

  return (
    <Card>
      <CardHeader className="flex flex-wrap items-start justify-between gap-3">
        <div className="grid gap-1">
          <CardTitle>Unanswered questions</CardTitle>
          <CardDescription>
            Questions your documents don&apos;t cover well. Add a document that answers them.
          </CardDescription>
        </div>
        <label className="flex items-center gap-2 text-xs text-muted-foreground">
          Why
          <NativeSelect
            value={reason ?? ""}
            onChange={(event) => setReason((event.target.value || null) as UnansweredReason | null)}
          >
            <option value="">All reasons</option>
            {Object.entries(REASONS).map(([value, { label }]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </NativeSelect>
        </label>
      </CardHeader>
      <CardContent>
        {query.isPending && <p className="text-sm text-muted-foreground">Loading questions…</p>}
        {query.isError && <p className="text-sm text-destructive">Could not load the questions.</p>}
        {data?.total === 0 && (
          <p className="py-8 text-center text-sm text-muted-foreground">
            {reason
              ? "No questions for this reason in this period."
              : "Every question in this period was answered. Nothing to fix."}
          </p>
        )}
        {data && data.total > 0 && (
          <>
            <ul className="divide-y">
              {data.items.map((item) => (
                <UnansweredRow key={item.message_id} item={item} />
              ))}
            </ul>
            <Pager
              page={page}
              pageSize={UNANSWERED_PAGE_SIZE}
              total={data.total}
              onPage={setPage}
              noun="questions"
            />
          </>
        )}
      </CardContent>
    </Card>
  );
}

function UnansweredRow({ item }: { item: UnansweredQuestion }) {
  const href = item.channel === "widget" ? `/conversations/${item.conversation_id}` : `/chat/${item.conversation_id}`;
  return (
    <li className="grid gap-2 py-3 sm:grid-cols-[1fr_auto] sm:gap-6">
      <div className="min-w-0">
        <p className="font-medium break-words">{item.question ?? "(question deleted)"}</p>
        <p className="mt-0.5 line-clamp-2 text-xs text-muted-foreground">Answer: {item.answer}</p>
        {item.comment && (
          <p className="mt-1.5 border-l-2 pl-2 text-xs">
            <span className="text-muted-foreground">Their comment: </span>
            {item.comment}
          </p>
        )}
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
          <ReasonBadge reason={item.reason} />
          <span>{item.channel === "widget" ? "Website" : "Dashboard"}</span>
          <span aria-hidden>·</span>
          <time dateTime={item.created_at}>{formatWhen(item.created_at)}</time>
        </div>
      </div>
      <div className="flex items-start gap-1 sm:flex-col sm:items-end">
        <LinkButton href="/knowledge-base" variant="outline" size="xs">
          <FilePlusIcon aria-hidden />
          Add document
        </LinkButton>
        {item.can_open && (
          <LinkButton href={href} variant="ghost" size="xs" className="text-muted-foreground">
            <MessageSquareTextIcon aria-hidden />
            Open conversation
          </LinkButton>
        )}
      </div>
    </li>
  );
}
