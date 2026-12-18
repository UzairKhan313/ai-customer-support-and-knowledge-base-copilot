import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, orgHeaders } from "@/lib/api";
import type {
  EvalDataset,
  EvalQuestion,
  EvalQuestionInput,
  RetrievalCheck,
  RetrievalCheckSettings,
} from "@/types/api";

export const evaluationKeys = {
  datasets: (orgId: string) => ["orgs", orgId, "evaluation", "datasets"] as const,
  dataset: (orgId: string, id: string) => ["orgs", orgId, "evaluation", "datasets", id] as const,
  questions: (orgId: string, id: string) =>
    ["orgs", orgId, "evaluation", "datasets", id, "questions"] as const,
};

export function useDatasets(orgId: string) {
  return useQuery({
    queryKey: evaluationKeys.datasets(orgId),
    queryFn: () => api.get<EvalDataset[]>("/evaluation/datasets", { headers: orgHeaders(orgId) }),
  });
}

export function useDataset(orgId: string, datasetId: string) {
  return useQuery({
    queryKey: evaluationKeys.dataset(orgId, datasetId),
    queryFn: () =>
      api.get<EvalDataset>(`/evaluation/datasets/${datasetId}`, { headers: orgHeaders(orgId) }),
  });
}

export function useQuestions(orgId: string, datasetId: string) {
  return useQuery({
    queryKey: evaluationKeys.questions(orgId, datasetId),
    queryFn: () =>
      api.get<EvalQuestion[]>(`/evaluation/datasets/${datasetId}/questions`, {
        headers: orgHeaders(orgId),
      }),
  });
}

export function useCreateDataset(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (values: { name: string; description: string }) =>
      api.post<EvalDataset>("/evaluation/datasets", values, { headers: orgHeaders(orgId) }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: evaluationKeys.datasets(orgId) }),
  });
}

export function useUpdateDataset(orgId: string, datasetId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (values: { name: string; description: string }) =>
      api.patch<EvalDataset>(`/evaluation/datasets/${datasetId}`, values, {
        headers: orgHeaders(orgId),
      }),
    onSuccess: (dataset) => {
      queryClient.setQueryData(evaluationKeys.dataset(orgId, datasetId), dataset);
      void queryClient.invalidateQueries({ queryKey: evaluationKeys.datasets(orgId), exact: true });
    },
  });
}

export function useDeleteDataset(orgId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (datasetId: string) =>
      api.delete(`/evaluation/datasets/${datasetId}`, { headers: orgHeaders(orgId) }),
    onSuccess: (_, datasetId) => {
      queryClient.removeQueries({ queryKey: evaluationKeys.dataset(orgId, datasetId) });
      void queryClient.invalidateQueries({ queryKey: evaluationKeys.datasets(orgId), exact: true });
    },
  });
}

/** After any change to the questions: the list AND the dataset's question count. */
function useRefreshDataset(orgId: string, datasetId: string) {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: evaluationKeys.dataset(orgId, datasetId) });
    void queryClient.invalidateQueries({ queryKey: evaluationKeys.datasets(orgId), exact: true });
  };
}

export function useSaveQuestion(orgId: string, datasetId: string) {
  const refresh = useRefreshDataset(orgId, datasetId);
  return useMutation({
    // No id: a new question. With an id: edit that question.
    mutationFn: ({ id, values }: { id?: string; values: EvalQuestionInput }) => {
      const base = `/evaluation/datasets/${datasetId}/questions`;
      const headers = orgHeaders(orgId);
      return id
        ? api.patch<EvalQuestion>(`${base}/${id}`, values, { headers })
        : api.post<EvalQuestion>(base, values, { headers });
    },
    onSuccess: refresh,
  });
}

export function useDeleteQuestion(orgId: string, datasetId: string) {
  const refresh = useRefreshDataset(orgId, datasetId);
  return useMutation({
    mutationFn: (questionId: string) =>
      api.delete(`/evaluation/datasets/${datasetId}/questions/${questionId}`, {
        headers: orgHeaders(orgId),
      }),
    onSuccess: refresh,
  });
}

export function useImportQuestions(orgId: string, datasetId: string) {
  const refresh = useRefreshDataset(orgId, datasetId);
  return useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return api.post<{ imported: number }>(`/evaluation/datasets/${datasetId}/import`, form, {
        headers: orgHeaders(orgId),
      });
    },
    onSuccess: refresh,
  });
}

/** M54: search every question (no LLM, nothing saved) and score what was found. */
export function useRetrievalCheck(orgId: string, datasetId: string) {
  return useMutation({
    mutationFn: (settings: RetrievalCheckSettings) =>
      api.post<RetrievalCheck>(`/evaluation/datasets/${datasetId}/retrieval-check`, settings, {
        headers: orgHeaders(orgId),
      }),
  });
}
