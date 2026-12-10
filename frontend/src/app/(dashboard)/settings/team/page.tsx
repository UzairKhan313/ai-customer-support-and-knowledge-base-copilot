"use client";

import { useCurrentOrg } from "@/components/org/org-provider";
import { InviteMemberCard } from "@/components/team/invite-member-card";
import { MembersCard } from "@/components/team/members-card";
import { PendingInvitationsCard } from "@/components/team/pending-invitations-card";
import { hasRoleAtLeast } from "@/lib/roles";

export default function TeamSettingsPage() {
  const { currentOrg } = useCurrentOrg();
  // Hide admin-only UI from members (the backend enforces it anyway)
  const isAdmin = hasRoleAtLeast(currentOrg.role, "admin");

  return (
    <div className="grid gap-6">
      {isAdmin && <InviteMemberCard orgId={currentOrg.id} />}
      <MembersCard orgId={currentOrg.id} canManage={isAdmin} />
      {isAdmin && <PendingInvitationsCard orgId={currentOrg.id} />}
    </div>
  );
}
