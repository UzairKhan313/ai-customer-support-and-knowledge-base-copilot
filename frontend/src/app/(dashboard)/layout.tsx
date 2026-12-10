import type { ReactNode } from "react";

import { RequireAuth } from "@/components/auth/require-auth";
import { DashboardShell } from "@/components/dashboard/dashboard-shell";
import { OrgProvider } from "@/components/org/org-provider";

// Every page in (dashboard): logged in → workspace selected → sidebar layout
export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <RequireAuth>
      <OrgProvider>
        <DashboardShell>{children}</DashboardShell>
      </OrgProvider>
    </RequireAuth>
  );
}
