"use client";

import { toast } from "sonner";

import { CreateOrgForm } from "@/components/org/create-org-form";
import { useCurrentOrg } from "@/components/org/org-provider";
import { RenameOrgForm } from "@/components/org/rename-org-form";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { hasRoleAtLeast, ROLE_LABELS } from "@/lib/roles";

export default function GeneralSettingsPage() {
  const { currentOrg, switchOrg } = useCurrentOrg();
  const canRename = hasRoleAtLeast(currentOrg.role, "admin");

  return (
    <div className="grid gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Workspace</CardTitle>
          <CardDescription>
            Slug <code className="font-mono">{currentOrg.slug}</code> · Your role:{" "}
            {ROLE_LABELS[currentOrg.role]}
          </CardDescription>
        </CardHeader>
        <CardContent>
          {canRename ? (
            // key: reset the form when switching workspace
            <RenameOrgForm key={currentOrg.id} org={currentOrg} />
          ) : (
            <p className="text-sm text-muted-foreground">
              Only admins and owners can rename this workspace.
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Create a new workspace</CardTitle>
          <CardDescription>
            A separate knowledge base, assistants and team, e.g. for another business or client.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <CreateOrgForm
            onCreated={(org) => {
              switchOrg(org.id);
              toast.success(`Created and switched to ${org.name}`);
            }}
          />
        </CardContent>
      </Card>
    </div>
  );
}
