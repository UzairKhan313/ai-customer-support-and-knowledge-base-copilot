import { AVATARS, readableTextColor } from "@/lib/assistants";
import { cn } from "@/lib/utils";
import type { AssistantAvatar as AvatarName } from "@/types/api";

/** The assistant's icon on its brand colour, as visitors will see it in the widget. */
export function AssistantAvatar({
  avatar,
  color,
  className,
}: {
  avatar: AvatarName;
  color: string;
  className?: string;
}) {
  const Icon = AVATARS[avatar]?.icon ?? AVATARS.sparkles.icon;
  return (
    <span
      className={cn("inline-flex size-9 shrink-0 items-center justify-center rounded-full", className)}
      style={{ backgroundColor: color, color: readableTextColor(color) }}
      aria-hidden
    >
      <Icon className="size-[55%]" />
    </span>
  );
}
