import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, orgHeaders } from "@/lib/api";
import type {
  EvalDataset,
  EvalQuestion,
  EvalQuestionInput,
  EvalRun,
  EvalRunDetail,
  Experiment,
  RetrievalCheck,
  RetrievalCheckSettings,
  SetupKey,
} from "@/types/api";

export const evaluationKeys = {
  datasets: (orgId: string) => ["orgs", orgId, "evaluation", "datasets"] as const,
  dataset: (orgId: string, id: string) => ["orgs", orgId, "evaluation", "datasets", id] as const,
  questions: (orgId: string, id: string) =>
    ["orgs", orgId, "evaluation", "datasets", id, "questions"] as const,
  runs: (orgId: string, datasetId: string) =>
    ["orgs", orgId, "evaluation", "datasets", datasetId, "runs"] as const,
  run: (orgId: string, runId: string) => ["orgs", orgId, "evaluation", "runs", runId] as const,
  experiments: (orgId: string, datasetId: string) =>
    ["orgs", orgId, "evaluation", "datasets", datasetId, "experiments"] as const,
  experiment: (orgId: string, id: string) =>
    ["orgs", orgId, "evaluation", "experiments", id] as const,
};

const RUN_POLL_MS = 3000;
const isActive = (run: EvalRun) => run.status === "queued" || run.status === "running";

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

// ---------- M55: evaluation runs ----------

export function useRuns(orgId: string, datasetId: string) {
  return useQuery({
    queryKey: evaluationKeys.runs(orgId, datasetId),
    queryFn: () =>
      api.get<EvalRun[]>(`/evaluation/datasets/${datasetId}/runs`, { headers: orgHeaders(orgId) }),
    // Watch progress while a run is going; stop polling once every run has finished
    refetchInterval: (query) => (query.state.data?.some(isActive) ? RUN_POLL_MS : false),
  });
}

export function useRun(orgId: string, runId: string) {
  return useQuery({
    queryKey: evaluationKeys.run(orgId, runId),
    queryFn: () =>
      api.get<EvalRunDetail>(`/evaluation/runs/${runId}`, { headers: orgHeaders(orgId) }),
    refetchInterval: (query) =>
      query.state.data && isActive(query.state.data.run) ? RUN_POLL_MS : false,
  });
}

export function useStartRun(orgId: string, datasetId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (settings: RetrievalCheckSettings) =>
      api.post<EvalRun>(`/evaluation/datasets/${datasetId}/runs`, settings, {
        headers: orgHeaders(orgId),
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: evaluationKeys.runs(orgId, datasetId) }),
  });
}

export function useDeleteRun(orgId: string, datasetId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (runId: string) =>
      api.delete(`/evaluation/runs/${runId}`, { headers: orgHeaders(orgId) }),
    onSuccess: (_, runId) => {
      queryClient.removeQueries({ queryKey: evaluationKeys.run(orgId, runId) });
      void queryClient.invalidateQueries({ queryKey: evaluationKeys.runs(orgId, datasetId) });
    },
  });
}

// ---------- M56: experiments ----------

const experimentActive = (experiment: Experiment) =>
  experiment.setups.some((setup) => setup.run && isActive(setup.run));

export function useExperiments(orgId: string, datasetId: string) {
  return useQuery({
    queryKey: evaluationKeys.experiments(orgId, datasetId),
    queryFn: () =>
      api.get<Experiment[]>(`/evaluation/datasets/${datasetId}/experiments`, {
        headers: orgHeaders(orgId),
      }),
    refetchInterval: (query) => (query.state.data?.some(experimentActive) ? RUN_POLL_MS : false),
  });
}

export function useExperiment(orgId: string, experimentId: string) {
  return useQuery({
    queryKey: evaluationKeys.experiment(orgId, experimentId),
    queryFn: () =>
      api.get<Experiment>(`/evaluation/experiments/${experimentId}`, { headers: orgHeaders(orgId) }),
    refetchInterval: (query) =>
      query.state.data && experimentActive(query.state.data) ? RUN_POLL_MS : false,
  });
}

export type ExperimentInput = { setups: SetupKey[]; top_k: number; grade_answers: boolean };

export function useStartExperiment(orgId: string, datasetId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: ExperimentInput) =>
      api.post<Experiment>(`/evaluation/datasets/${datasetId}/experiments`, input, {
        headers: orgHeaders(orgId),
      }),
    onSuccess: () =>
      queryClient.invalidateQueries({ queryKey: evaluationKeys.experiments(orgId, datasetId) }),
  });
}

export function useDeleteExperiment(orgId: string, datasetId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (experimentId: string) =>
      api.delete(`/evaluation/experiments/${experimentId}`, { headers: orgHeaders(orgId) }),
    onSuccess: (_, experimentId) => {
      queryClient.removeQueries({ queryKey: evaluationKeys.experiment(orgId, experimentId) });
      void queryClient.invalidateQueries({ queryKey: evaluationKeys.experiments(orgId, datasetId) });
    },
  });
}
