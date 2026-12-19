import type { ChatMessage } from "@/types/api";

// Same rule as the backend's normalize_citations (M33): some models write 【1】 instead of [1].
// The backend cleans the final text; this cleans the text WHILE it streams.
const LENTICULAR = /【(\d+(?:\s*,\s*\d+)*)(?:†[^】]*)?】/g;

export function normalizeCitations(text: string): string {
  return text.replace(LENTICULAR, "[$1]");
}

/**
 * "returns accepted [1][2, 3]" → markdown links "[1](#cite-1)…" so the markdown renderer
 * gives us a place to put a clickable citation badge.
 */
export function linkCitations(text: string): string {
  return normalizeCitations(text).replace(/\[(\d+(?:\s*,\s*\d+)*)\](?!\()/g, (_, group: string) =>
    group
      .split(",")
      .map((number) => `[${number.trim()}](#cite-${number.trim()})`)
      .join(""),
  );
}

// Same sentence as the backend's NO_ANSWER (M33)
const NO_ANSWER = "i don't know based on the available documents";

/** The assistant's fixed "not in your documents" reply. */
export function isNoAnswer(text: string): boolean {
  return text.trim().toLowerCase().replace(/[.’]/g, (c) => (c === "’" ? "'" : "")) === NO_ANSWER;
}

/** M57: the claims the sources don't back, if the hallucination check flagged the answer. */
export function flaggedClaims(message: ChatMessage): string[] | null {
  return message.faithfulness_check === "unsupported" ? (message.unsupported_claims ?? []) : null;
}

const CHECK_WINDOW_MS = 2 * 60 * 1000;

/** M57: a fresh answer whose check is still running (older ones: the worker was down). */
export function isBeingChecked(message: ChatMessage, now = Date.now()): boolean {
  return (
    message.faithfulness_check === "pending" && now - new Date(message.created_at).getTime() < CHECK_WINDOW_MS
  );
}
