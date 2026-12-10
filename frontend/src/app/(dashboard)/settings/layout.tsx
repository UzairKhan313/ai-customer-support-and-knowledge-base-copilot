import type { ReactNode } from "react";

import { PageHeader } from "@/components/dashboard/page-header";
import { SettingsNav } from "@/components/dashboard/settings-nav";

export default function SettingsLayout({ children }: { children: ReactNode }) {
  return (
    <>
      <PageHeader title="Settings" description="Manage your workspace and team." />
      <SettingsNav />
      <div className="mt-6">{children}</div>
    </>
  );
}
