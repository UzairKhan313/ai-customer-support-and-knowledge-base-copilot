"use client";

import {
  BookOpenIcon,
  BotIcon,
  ChartColumnIcon,
  FlaskConicalIcon,
  LayoutDashboardIcon,
  LogOutIcon,
  MessageCircleIcon,
  MessagesSquareIcon,
  SettingsIcon,
  SparklesIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { toast } from "sonner";

import { useAuth } from "@/components/auth/auth-provider";
import { OrgSwitcher } from "@/components/dashboard/org-switcher";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const NAV_ITEMS = [
  { href: "/dashboard", label: "Overview", icon: LayoutDashboardIcon },
  { href: "/knowledge-base", label: "Knowledge Base", icon: BookOpenIcon },
  { href: "/chat", label: "Chat", icon: MessageCircleIcon },
  { href: "/assistants", label: "Assistants", icon: BotIcon },
  { href: "/conversations", label: "Conversations", icon: MessagesSquareIcon },
  { href: "/analytics", label: "Analytics", icon: ChartColumnIcon },
  { href: "/evaluation", label: "Evaluation", icon: FlaskConicalIcon },
  { href: "/settings", label: "Settings", icon: SettingsIcon },
];

export function Sidebar() {
  const pathname = usePathname();
  const { user, logout } = useAuth();

  async function handleLogout() {
    await logout(); // RequireAuth then redirects to /login
    toast.success("You have been logged out");
  }

  return (
    <aside className="flex shrink-0 flex-col gap-5 border-b bg-muted/30 p-4 md:sticky md:top-0 md:h-dvh md:w-64 md:border-r md:border-b-0">
      <Link href="/dashboard" className="flex items-center gap-2 px-2 font-semibold">
        <SparklesIcon className="size-5" />
        AI Support Copilot
      </Link>

      <OrgSwitcher />

      {/* Horizontal scroll on mobile, vertical list on desktop */}
      <nav aria-label="Main" className="flex gap-1 overflow-x-auto md:flex-1 md:flex-col md:overflow-visible">
        {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
          const active = pathname === href || pathname.startsWith(`${href}/`);
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "flex items-center gap-2 rounded-md px-2 py-1.5 text-sm whitespace-nowrap text-muted-foreground transition-colors hover:bg-muted hover:text-foreground",
                active && "bg-muted font-medium text-foreground",
              )}
            >
              <Icon className="size-4" />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="flex items-center justify-between gap-2 border-t pt-4">
        <div className="min-w-0 px-2">
          <p className="truncate text-sm font-medium">{user?.full_name ?? user?.email}</p>
          {user?.full_name && (
            <p className="truncate text-xs text-muted-foreground">{user.email}</p>
          )}
        </div>
        <Button variant="ghost" size="icon-sm" aria-label="Log out" onPress={handleLogout}>
          <LogOutIcon />
        </Button>
      </div>
    </aside>
  );
}
