import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, orgHeaders } from "@/lib/api";
import { isInProgress } from "@/lib/documents";
import type { DocumentChunk, KnowledgeDocument } from "@/types/api";

const POLL_INTERVAL_MS = 3000;

// Under ["orgs", orgId]: each workspace has its own cache (see orgKeys)
export const documentKeys = {
  all: (orgId: string) => ["orgs", orgId, "documents"] as const,
  detail: (orgId: string, id: string) => ["orgs", orgId, "documents", id] as const,
  chunks: (orgId: string, id: string) => ["orgs", orgId, "documents", id, "chunks"] as const,
};

export function useDocuments(orgId: string) {
  return useQuery({
    queryKey: documentKeys.all(orgId),
    queryFn: () =>
      api.get<KnowledgeDocument[]>("/documents?limit=100", { headers: orgHeaders(orgId) }),
    // Poll only while the worker is busy with something; stop once everything is done
    refetchInterval: (query) =>
      query.state.data?.some((document) => isInProgress(document.status))
        ? POLL_INTERVAL_MS
        : false,
  });
}

export function useDocument(orgId: string, documentId: string) {
  return useQuery({
    queryKey: documentKeys.detail(orgId, documentId),
    queryFn: () =>
      api.get<KnowledgeDocument>(`/documents/${documentId}`, { headers: orgHeaders(orgId) }),
    refetchInterval: (query) =>
      query.state.data && isInProgress(query.state.data.status) ? POLL_INTERVAL_MS : false,
  });
}

export function useDocumentChunks(orgId: string, documentId: string, enabled: boolean) {
  return useQuery({
    queryKey: documentKeys.chunks(orgId, documentId),
    queryFn: () =>
      api.get<DocumentChunk[]>(`/documents/${documentId}/chunks?limit=200`, {
        headers: orgHeaders(orgId),
      }),
    enabled, // only "ready" documents have chunks
  });
}

export function useUploadDocument(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return api.post<KnowledgeDocument>("/documents/upload", form, {
        headers: orgHeaders(orgId),
      });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: documentKeys.all(orgId) }),
  });
}

export function useAddUrlDocument(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (payload: { url: string; title?: string }) =>
      api.post<KnowledgeDocument>("/documents/url", payload, { headers: orgHeaders(orgId) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: documentKeys.all(orgId) }),
  });
}

export function useRetryDocument(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) =>
      api.post<KnowledgeDocument>(`/documents/${documentId}/retry`, undefined, {
        headers: orgHeaders(orgId),
      }),
    // Prefix match: refreshes the list AND the detail page
    onSuccess: () => queryClient.invalidateQueries({ queryKey: documentKeys.all(orgId) }),
  });
}

export function useDeleteDocument(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (documentId: string) =>
      api.delete<void>(`/documents/${documentId}`, { headers: orgHeaders(orgId) }),
    onSuccess: (_data, documentId) => {
      queryClient.removeQueries({ queryKey: documentKeys.detail(orgId, documentId) });
      return queryClient.invalidateQueries({ queryKey: documentKeys.all(orgId) });
    },
  });
}