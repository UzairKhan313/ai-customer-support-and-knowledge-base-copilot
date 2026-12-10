"use client";

import Link from "next/link";

import { useCurrentOrg } from "@/components/org/org-provider";
import { NativeSelect } from "@/components/shared/native-select";
import { ROLE_LABELS } from "@/lib/roles";

export function OrgSwitcher() {
  const { organizations, currentOrg, switchOrg } = useCurrentOrg();

  return (
    <div className="grid gap-1.5">
      <label htmlFor="org-switcher" className="px-2 text-xs font-medium text-muted-foreground">
        Workspace
      </label>
      <NativeSelect
        id="org-switcher"
        className="w-full"
        value={currentOrg.id}
        onChange={(event) => switchOrg(event.target.value)}
      >
        {organizations.map((org) => (
          <option key={org.id} value={org.id}>
            {org.name}
          </option>
        ))}
      </NativeSelect>
      <div className="flex items-center justify-between px-2 text-xs text-muted-foreground">
        <span>{ROLE_LABELS[currentOrg.role]}</span>
        <Link href="/settings" className="hover:text-foreground hover:underline">
          + New workspace
        </Link>
      </div>
    </div>
  );
}
