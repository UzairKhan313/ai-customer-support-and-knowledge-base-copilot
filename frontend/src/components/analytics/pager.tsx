import { ChevronLeftIcon, ChevronRightIcon } from "lucide-react";

import { Button } from "@/components/ui/button";

export function Pager({
  page,
  pageSize,
  total,
  onPage,
  noun,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
  noun: string;
}) {
  if (total <= pageSize) return null;
  const from = page * pageSize + 1;
  const to = Math.min(total, from + pageSize - 1);
  return (
    <div className="mt-3 flex items-center justify-between gap-3 border-t pt-3 text-xs text-muted-foreground">
      <span>
        {from}–{to} of {total} {noun}
      </span>
      <div className="flex gap-1">
        <Button variant="outline" size="sm" isDisabled={page === 0} onPress={() => onPage(page - 1)}>
          <ChevronLeftIcon /> Newer
        </Button>
        <Button variant="outline" size="sm" isDisabled={to >= total} onPress={() => onPage(page + 1)}>
          Older <ChevronRightIcon />
        </Button>
      </div>
    </div>
  );
}
