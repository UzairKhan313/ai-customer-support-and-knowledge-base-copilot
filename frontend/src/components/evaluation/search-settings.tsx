"use client";

import { NativeSelect } from "@/components/shared/native-select";
import type { RetrievalCheckSettings } from "@/types/api";

export const DEFAULT_SEARCH: RetrievalCheckSettings = { use_keyword: true, use_rerank: true, top_k: 5 };

/** Which search to test: shared by the search check (M54) and evaluation runs (M55). */
export function SearchSettingsFields({
  value,
  onChange,
}: {
  value: RetrievalCheckSettings;
  onChange: (value: RetrievalCheckSettings) => void;
}) {
  return (
    <>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          className="size-4 accent-foreground"
          checked={value.use_keyword}
          onChange={(event) => onChange({ ...value, use_keyword: event.target.checked })}
        />
        Keyword search too (hybrid)
      </label>
      <label className="flex items-center gap-2">
        <input
          type="checkbox"
          className="size-4 accent-foreground"
          checked={value.use_rerank}
          onChange={(event) => onChange({ ...value, use_rerank: event.target.checked })}
        />
        Reranker
      </label>
      <label className="flex items-center gap-2">
        Use the top
        <NativeSelect
          value={value.top_k}
          onChange={(event) => onChange({ ...value, top_k: Number(event.target.value) })}
        >
          {[1, 3, 5, 10].map((k) => (
            <option key={k} value={k}>
              {k}
            </option>
          ))}
        </NativeSelect>
        results
      </label>
    </>
  );
}

export function describeSearch(settings: RetrievalCheckSettings): string {
  const search = settings.use_keyword ? "Hybrid search" : "Meaning-only search";
  return `${search}${settings.use_rerank ? " + reranker" : ""}, top ${settings.top_k}`;
}
