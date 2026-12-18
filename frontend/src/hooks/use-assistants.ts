import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, orgHeaders } from "@/lib/api";
import type { ApiKey, AskResult, Assistant, AssistantInput, AssistantTone } from "@/types/api";

// Under ["orgs", orgId]: each workspace has its own cache
export const assistantKeys = {
  all: (orgId: string) => ["orgs", orgId, "assistants"] as const,
  detail: (orgId: string, id: string) => ["orgs", orgId, "assistants", id] as const,
  apiKey: (orgId: string, id: string) => ["orgs", orgId, "assistants", id, "api-key"] as const,
};

export function useAssistants(orgId: string) {
  return useQuery({
    queryKey: assistantKeys.all(orgId),
    queryFn: () => api.get<Assistant[]>("/assistants", { headers: orgHeaders(orgId) }),
  });
}

export function useAssistant(orgId: string, assistantId: string) {
  return useQuery({
    queryKey: assistantKeys.detail(orgId, assistantId),
    queryFn: () => api.get<Assistant>(`/assistants/${assistantId}`, { headers: orgHeaders(orgId) }),
  });
}

export function useCreateAssistant(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: AssistantInput) =>
      api.post<Assistant>("/assistants", input, { headers: orgHeaders(orgId) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: assistantKeys.all(orgId) }),
  });
}

export function useUpdateAssistant(orgId: string, assistantId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (changes: Partial<AssistantInput>) =>
      api.patch<Assistant>(`/assistants/${assistantId}`, changes, { headers: orgHeaders(orgId) }),
    onSuccess: (assistant) => {
      queryClient.setQueryData(assistantKeys.detail(orgId, assistantId), assistant);
      // Making one the default changes another one too: refresh the whole list
      return queryClient.invalidateQueries({ queryKey: assistantKeys.all(orgId) });
    },
  });
}

export function useDeleteAssistant(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (assistantId: string) =>
      api.delete<void>(`/assistants/${assistantId}`, { headers: orgHeaders(orgId) }),
    onSuccess: (_, assistantId) => {
      queryClient.removeQueries({ queryKey: assistantKeys.detail(orgId, assistantId) });
      return queryClient.invalidateQueries({ queryKey: assistantKeys.all(orgId) });
    },
  });
}

/** Ask a question with the editor's current (unsaved) settings. Nothing is saved. */
export function usePreviewAnswer(orgId: string) {
  return useMutation({
    mutationFn: (draft: { question: string; name: string; tone: AssistantTone; instructions: string }) =>
      api.post<AskResult>("/assistants/preview", draft, { headers: orgHeaders(orgId) }),
  });
}

// ---------- website access (M45) ----------

export function useApiKey(orgId: string, assistantId: string) {
  return useQuery({
    queryKey: assistantKeys.apiKey(orgId, assistantId),
    queryFn: () =>
      api.get<ApiKey>(`/assistants/${assistantId}/api-key`, { headers: orgHeaders(orgId) }),
  });
}

export function useRegenerateApiKey(orgId: string, assistantId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: () =>
      api.post<ApiKey>(`/assistants/${assistantId}/api-key/regenerate`, undefined, {
        headers: orgHeaders(orgId),
      }),
    onSuccess: (apiKey) => queryClient.setQueryData(assistantKeys.apiKey(orgId, assistantId), apiKey),
  });
}

export function useSetAllowedDomains(orgId: string, assistantId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (allowedDomains: string[]) =>
      api.put<ApiKey>(
        `/assistants/${assistantId}/api-key/allowed-domains`,
        { allowed_domains: allowedDomains },
        { headers: orgHeaders(orgId) },
      ),
    onSuccess: (apiKey) => queryClient.setQueryData(assistantKeys.apiKey(orgId, assistantId), apiKey),
  });
}
