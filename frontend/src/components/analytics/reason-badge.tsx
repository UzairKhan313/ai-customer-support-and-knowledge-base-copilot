import { CircleHelpIcon, SearchXIcon, ThumbsDownIcon } from "lucide-react";

import { REASONS } from "@/lib/analytics";
import type { UnansweredReason } from "@/types/api";

const ICONS = { no_answer: SearchXIcon, low_confidence: CircleHelpIcon, thumbs_down: ThumbsDownIcon };

/** Why an answer was flagged (M50): icon + words, never colour alone. */
export function ReasonBadge({ reason }: { reason: UnansweredReason }) {
  const Icon = ICONS[reason];
  return (
    <span
      className="inline-flex items-center gap-1 rounded-md bg-muted px-1.5 py-0.5 text-xs font-medium whitespace-nowrap"
      title={REASONS[reason].description}
    >
      <Icon className="size-3 text-muted-foreground" aria-hidden />
      {REASONS[reason].label}
    </span>
  );
}
