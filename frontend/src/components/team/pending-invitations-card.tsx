"use client";

import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useInvitations, useRevokeInvitation } from "@/hooks/use-team";
import { ROLE_LABELS } from "@/lib/roles";
import type { Invitation } from "@/types/api";

export function PendingInvitationsCard({ orgId }: { orgId: string }) {
  const { data: invitations, isPending, isError } = useInvitations(orgId, true);
  const revoke = useRevokeInvitation(orgId);

  async function handleRevoke(invitation: Invitation) {
    try {
      await revoke.mutateAsync(invitation.id);
      toast.success(`Invitation for ${invitation.email} revoked`);
    } catch {
      toast.error("Could not revoke the invitation");
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Pending invitations</CardTitle>
        <CardDescription>Invite links that haven&apos;t been used yet.</CardDescription>
      </CardHeader>
      <CardContent>
        {isPending && <p className="text-sm text-muted-foreground">Loading…</p>}
        {isError && <p className="text-sm text-destructive">Could not load invitations.</p>}
        {invitations?.length === 0 && (
          <p className="text-sm text-muted-foreground">No pending invitations.</p>
        )}
        {invitations && invitations.length > 0 && (
          <ul className="divide-y">
            {invitations.map((invitation) => (
              <li key={invitation.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{invitation.email}</p>
                  <p className="text-sm text-muted-foreground">
                    {ROLE_LABELS[invitation.role]} · expires{" "}
                    {new Date(invitation.expires_at).toLocaleDateString()}
                  </p>
                </div>
                <Button
                  variant="ghost"
                  size="sm"
                  isDisabled={revoke.isPending}
                  onPress={() => handleRevoke(invitation)}
                >
                  Revoke
                </Button>
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
