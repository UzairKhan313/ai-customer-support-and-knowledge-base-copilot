"use client";

import { Trash2Icon } from "lucide-react";
import { toast } from "sonner";

import { useAuth } from "@/components/auth/auth-provider";
import { NativeSelect } from "@/components/shared/native-select";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useChangeMemberRole, useMembers, useRemoveMember } from "@/hooks/use-team";
import { ApiError } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/roles";
import type { AssignableRole, Member } from "@/types/api";

function errorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback;
}

export function MembersCard({ orgId, canManage }: { orgId: string; canManage: boolean }) {
  const { user } = useAuth();
  const { data: members, isPending, isError } = useMembers(orgId);
  const changeRole = useChangeMemberRole(orgId);
  const removeMember = useRemoveMember(orgId);

  async function handleRoleChange(member: Member, role: AssignableRole) {
    try {
      await changeRole.mutateAsync({ userId: member.user_id, role });
      toast.success(`${member.email} is now ${ROLE_LABELS[role].toLowerCase()}`);
    } catch (error) {
      toast.error(errorMessage(error, "Could not change the role"));
    }
  }

  async function handleRemove(member: Member) {
    if (!window.confirm(`Remove ${member.email} from this workspace?`)) return;
    try {
      await removeMember.mutateAsync(member.user_id);
      toast.success(`${member.email} was removed`);
    } catch (error) {
      toast.error(errorMessage(error, "Could not remove the member"));
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Members</CardTitle>
        <CardDescription>
          {members ? `${members.length} with access to this workspace` : "People with access to this workspace"}
        </CardDescription>
      </CardHeader>
      <CardContent>
        {isPending && <p className="text-sm text-muted-foreground">Loading members…</p>}
        {isError && <p className="text-sm text-destructive">Could not load members.</p>}
        {members && (
          <ul className="divide-y">
            {members.map((member) => {
              const isSelf = member.user_id === user?.id;
              // Same rules as the backend: owner is protected, nobody edits themselves
              const editable = canManage && member.role !== "owner" && !isSelf;
              return (
                <li key={member.user_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium">
                      {member.full_name ?? member.email}
                      {isSelf && <span className="ml-1 font-normal text-muted-foreground">(you)</span>}
                    </p>
                    {member.full_name && (
                      <p className="truncate text-sm text-muted-foreground">{member.email}</p>
                    )}
                  </div>

                  {editable ? (
                    <div className="flex items-center gap-2">
                      <NativeSelect
                        aria-label={`Role of ${member.email}`}
                        value={member.role}
                        disabled={changeRole.isPending}
                        onChange={(event) =>
                          handleRoleChange(member, event.target.value as AssignableRole)
                        }
                      >
                        <option value="member">Member</option>
                        <option value="admin">Admin</option>
                      </NativeSelect>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label={`Remove ${member.email}`}
                        onPress={() => handleRemove(member)}
                      >
                        <Trash2Icon />
                      </Button>
                    </div>
                  ) : (
                    <span className="rounded-full border px-2 py-0.5 text-xs text-muted-foreground">
                      {ROLE_LABELS[member.role]}
                    </span>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
