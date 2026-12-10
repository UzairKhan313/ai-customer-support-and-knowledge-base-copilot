"use client";

import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";

import { CreateOrgForm } from "@/components/org/create-org-form";
import { FullPageLoader } from "@/components/shared/full-page-loader";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useOrganizations } from "@/hooks/use-organizations";
import { getStoredOrgId, setStoredOrgId } from "@/lib/active-org";
import type { Organization } from "@/types/api";

type OrgContextValue = {
  organizations: Organization[];
  currentOrg: Organization;
  switchOrg: (orgId: string) => void;
};

const OrgContext = createContext<OrgContextValue | null>(null);

/**
 * Loads the user's workspaces and tracks which one is selected.
 * Children only render once a workspace is selected, so they can always
 * rely on `useCurrentOrg().currentOrg`.
 */
export function OrgProvider({ children }: { children: ReactNode }) {
  const { data: organizations, isPending, isError, refetch } = useOrganizations();
  const [selectedId, setSelectedId] = useState<string | null>(getStoredOrgId);

  const switchOrg = useCallback((orgId: string) => {
    setStoredOrgId(orgId);
    setSelectedId(orgId);
  }, []);

  // Stored id no longer valid (removed from that org, other user on this browser) → first org
  const currentOrg =
    organizations?.find((org) => org.id === selectedId) ?? organizations?.[0] ?? null;

  const value = useMemo(
    () => (organizations && currentOrg ? { organizations, currentOrg, switchOrg } : null),
    [organizations, currentOrg, switchOrg],
  );

  if (isPending) return <FullPageLoader />;

  if (isError) {
    return (
      <CenteredCard title="Couldn't load your workspaces" description="Check that the backend is running.">
        <Button variant="outline" onPress={() => refetch()}>
          Try again
        </Button>
      </CenteredCard>
    );
  }

  if (!value) {
    // Users created before M15 (or who left every workspace) have no organization yet
    return (
      <CenteredCard
        title="Create your first workspace"
        description="A workspace holds your knowledge base, assistants and team."
      >
        <CreateOrgForm onCreated={(org) => switchOrg(org.id)} />
      </CenteredCard>
    );
  }

  return <OrgContext.Provider value={value}>{children}</OrgContext.Provider>;
}

function CenteredCard({
  title,
  description,
  children,
}: {
  title: string;
  description: string;
  children: ReactNode;
}) {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-12">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle className="text-xl">{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>
        <CardContent>{children}</CardContent>
      </Card>
    </main>
  );
}

export function useCurrentOrg(): OrgContextValue {
  const context = useContext(OrgContext);
  if (!context) throw new Error("useCurrentOrg must be used inside <OrgProvider>");
  return context;
}
