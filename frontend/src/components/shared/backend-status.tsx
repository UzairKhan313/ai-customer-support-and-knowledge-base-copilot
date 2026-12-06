"use client";

import { useHealth } from "@/hooks/use-health";
import { ApiError } from "@/lib/api";
import { cn } from "@/lib/utils";

type State = "checking" | "online" | "degraded" | "offline";

const STATES: Record<State, { label: string; dot: string }> = {
  checking: { label: "Checking backend…", dot: "bg-muted-foreground animate-pulse" },
  online: { label: "Backend online · Database connected", dot: "bg-green-500" },
  degraded: { label: "Backend online · Database unavailable", dot: "bg-yellow-500" },
  offline: { label: "Backend offline", dot: "bg-red-500" },
};

export function BackendStatus() {
  const { isPending, isError, error } = useHealth();

  let state: State = "online";
  if (isPending) state = "checking";
  else if (isError) {
    // 503 = FastAPI answered but the DB is down; anything else (network error) = backend down
    state = error instanceof ApiError && error.status === 503 ? "degraded" : "offline";
  }

  const { label, dot } = STATES[state];

  return (
    <div className="inline-flex items-center gap-2 rounded-full border px-3 py-1 text-xs text-muted-foreground">
      <span className={cn("size-2 rounded-full", dot)} />
      {label}
    </div>
  );
}