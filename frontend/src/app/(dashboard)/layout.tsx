import { type ReactNode, Suspense } from "react";

import { RequireAuth } from "@/components/auth/require-auth";
import { DashboardShell } from "@/components/dashboard/dashboard-shell";
import { OrgProvider } from "@/components/org/org-provider";
import { FullPageLoader } from "@/components/shared/full-page-loader";

// Every page in (dashboard): logged in → workspace selected → sidebar layout.
// Suspense: RequireAuth and the sidebar read the URL (usePathname). On routes with a dynamic
// segment like /knowledge-base/[documentId] the URL is only known at request time, so with
// cacheComponents Next.js needs a boundary to prerender the rest (static pages are unaffected).
export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense fallback={<FullPageLoader />}>
      <RequireAuth>
        <OrgProvider>
          <DashboardShell>{children}</DashboardShell>
        </OrgProvider>
      </RequireAuth>
    </Suspense>
  );
}