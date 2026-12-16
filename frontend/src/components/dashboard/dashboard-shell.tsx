"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { Sidebar } from "@/components/dashboard/sidebar";

// Pages that manage their own full-height layout (no page padding, no max width)
const FULL_BLEED = ["/chat"];

export function DashboardShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const fullBleed = FULL_BLEED.some((path) => pathname === path || pathname.startsWith(`${path}/`));

  return (
    <div className="flex flex-1 flex-col md:flex-row">
      <Sidebar />
      {fullBleed ? (
        <main className="min-w-0 flex-1">{children}</main>
      ) : (
        <main className="flex-1 px-6 py-8 md:px-10">
          <div className="mx-auto w-full max-w-5xl">{children}</div>
        </main>
      )}
    </div>
  );
}
