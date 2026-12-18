import Link from "next/link";

import { cn } from "@/lib/utils";

/** "Settings" and "Install" pages of one assistant. */
export function AssistantTabs({
  assistantId,
  active,
}: {
  assistantId: string;
  active: "settings" | "install";
}) {
  const tabs = [
    { key: "settings", label: "Settings", href: `/assistants/${assistantId}` },
    { key: "install", label: "Install on your website", href: `/assistants/${assistantId}/install` },
  ] as const;

  return (
    <nav aria-label="Assistant pages" className="-mt-4 mb-8 flex gap-6 border-b">
      {tabs.map((tab) => (
        <Link
          key={tab.key}
          href={tab.href}
          aria-current={tab.key === active ? "page" : undefined}
          className={cn(
            "-mb-px border-b-2 pb-2.5 text-sm font-medium outline-none transition-colors focus-visible:text-foreground",
            tab.key === active
              ? "border-foreground text-foreground"
              : "border-transparent text-muted-foreground hover:text-foreground",
          )}
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
