import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { orgKeys } from "@/hooks/use-organizations";
import { api, orgHeaders } from "@/lib/api";
import type { AssignableRole, Invitation, InvitationCreated, Member } from "@/types/api";

export function useMembers(orgId: string) {
  return useQuery({
    queryKey: orgKeys.members(orgId),
    queryFn: () => api.get<Member[]>("/orgs/current/members", { headers: orgHeaders(orgId) }),
  });
}

export function useInvitations(orgId: string, enabled: boolean) {
  return useQuery({
    queryKey: orgKeys.invitations(orgId),
    queryFn: () =>
      api.get<Invitation[]>("/orgs/current/invitations", { headers: orgHeaders(orgId) }),
    enabled, // only admins may list invitations
  });
}

export function useCreateInvitation(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { email: string; role: AssignableRole }) =>
      api.post<InvitationCreated>("/orgs/current/invitations", payload, {
        headers: orgHeaders(orgId),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: orgKeys.invitations(orgId) }),
  });
}

export function useRevokeInvitation(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (invitationId: string) =>
      api.delete<void>(`/orgs/current/invitations/${invitationId}`, {
        headers: orgHeaders(orgId),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: orgKeys.invitations(orgId) }),
  });
}

export function useChangeMemberRole(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ userId, role }: { userId: string; role: AssignableRole }) =>
      api.patch<Member>(`/orgs/current/members/${userId}`, { role }, {
        headers: orgHeaders(orgId),
      }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: orgKeys.members(orgId) }),
  });
}

export function useRemoveMember(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (userId: string) =>
      api.delete<void>(`/orgs/current/members/${userId}`, { headers: orgHeaders(orgId) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: orgKeys.members(orgId) }),
  });
}
