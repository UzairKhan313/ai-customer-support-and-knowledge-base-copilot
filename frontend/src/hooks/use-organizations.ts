import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, orgHeaders } from "@/lib/api";
import type { Organization } from "@/types/api";

// Query keys include the org id → each workspace has its own cache, so switching
// workspaces can never show the previous workspace's data.
export const orgKeys = {
  all: ["orgs"] as const,
  members: (orgId: string) => ["orgs", orgId, "members"] as const,
  invitations: (orgId: string) => ["orgs", orgId, "invitations"] as const,
};

export function useOrganizations() {
  return useQuery({
    queryKey: orgKeys.all,
    queryFn: () => api.get<Organization[]>("/orgs"),
  });
}

export function useCreateOrganization() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (name: string) => api.post<Organization>("/orgs", { name }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: orgKeys.all }),
  });
}

export function useRenameOrganization(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (name: string) =>
      api.patch<Organization>("/orgs/current", { name }, { headers: orgHeaders(orgId) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: orgKeys.all }),
  });
}

export function useAcceptInvitation() {
  return useMutation({
    mutationFn: (token: string) =>
      api.post<Organization>(`/invitations/${encodeURIComponent(token)}/accept`),
  });
}
