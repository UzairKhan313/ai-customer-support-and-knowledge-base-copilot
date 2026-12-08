import { Loader2Icon } from "lucide-react";

export function FullPageLoader() {
  return (
    <div className="flex flex-1 items-center justify-center py-20" aria-busy="true">
      <Loader2Icon className="size-6 animate-spin text-muted-foreground" />
      <span className="sr-only">Loading…</span>
    </div>
  );
}
