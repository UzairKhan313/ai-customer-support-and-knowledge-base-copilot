import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";
import type { HealthResponse } from "@/types/api";

export function useHealth() {
  return useQuery({
    queryKey: ["health"], // cache key: any component using ["health"] shares this data
    queryFn: () => api.get<HealthResponse>("/health"),
    refetchInterval: 30_000, // re-check every 30 s
  });
}