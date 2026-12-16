"use client";

import { Button } from "react-aria-components";

import { cn } from "@/lib/utils";

/** The small teal number inside an answer. Pressing it opens that source below the answer. */
export function CitationMarker({
  number,
  available,
  active,
  onPress,
}: {
  number: number;
  available: boolean; // false while streaming, before the citations event arrives
  active: boolean;
  onPress: () => void;
}) {
  const shape =
    "relative -top-1.5 mx-0.5 inline-flex h-4 min-w-4 items-center justify-center rounded-[4px] px-1 text-[0.65rem] leading-none font-semibold tabular-nums";

  if (!available) {
    return <span className={cn(shape, "bg-muted text-muted-foreground")}>{number}</span>;
  }
  return (
    <Button
      onPress={onPress}
      aria-label={`Show source ${number}`}
      aria-expanded={active}
      className={cn(
        shape,
        "cursor-pointer bg-evidence/10 text-evidence outline-none transition-colors hover:bg-evidence/20 focus-visible:ring-2 focus-visible:ring-evidence/40",
        active && "bg-evidence text-white hover:bg-evidence",
      )}
    >
      {number}
    </Button>
  );
}
