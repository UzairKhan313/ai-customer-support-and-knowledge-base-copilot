import type { ReactNode } from "react";

import { RequireAuth } from "@/components/auth/require-auth";

// Every page inside (dashboard) requires login. M18 adds the sidebar here.
export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <RequireAuth>
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-10">{children}</main>
    </RequireAuth>
  );
}
