import type { LucideIcon } from "lucide-react";

import { PageHeader } from "@/components/dashboard/page-header";

/** Placeholder for sections built in later modules. */
export function ComingSoon({
  title,
  description,
  module,
  icon: Icon,
}: {
  title: string;
  description: string;
  module: string;
  icon: LucideIcon;
}) {
  return (
    <>
      <PageHeader title={title} description={description} />
      <div className="flex flex-col items-center gap-3 rounded-xl border border-dashed px-6 py-16 text-center">
        <Icon className="size-8 text-muted-foreground" />
        <p className="font-medium">Coming soon</p>
        <p className="max-w-sm text-sm text-muted-foreground">This section is built in {module}.</p>
      </div>
    </>
  );
}
