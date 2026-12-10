import type { MemberRole } from "@/types/api";

// Same hierarchy as the backend (app/api/deps.py)
const ROLE_RANK: Record<MemberRole, number> = { member: 1, admin: 2, owner: 3 };

export function hasRoleAtLeast(role: MemberRole, minimum: MemberRole): boolean {
  return ROLE_RANK[role] >= ROLE_RANK[minimum];
}

export const ROLE_LABELS: Record<MemberRole, string> = {
  owner: "Owner",
  admin: "Admin",
  member: "Member",
};
