/**
 * The PUBLIC widget API (M46), used by the embed page (M47) on customers' websites.
 * No login and no cookies: the assistant's public key identifies it, and the backend checks
 * that the website showing the widget is on the key's allowed list (M45).
 */
import { ApiError } from "@/lib/api";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

export type WidgetAuth = {
  widgetKey: string;
  /** The website the embed page is framed on; null = opened directly on our own domain. */
  parent: string | null;
};

/**
 * Which website is showing this page. `location.ancestorOrigins` comes from the browser
 * itself, so the framing website can't fake it. Without it (some browsers), the referrer's
 * origin; if even that is missing, "unknown", which the backend refuses.
 */
export function detectEmbedParent(): string | null {
  if (window.self === window.top) return null; // not in a frame: our own domain
  const ancestors = window.location.ancestorOrigins;
  if (ancestors && ancestors.length > 0) return ancestors[0];
  try {
    if (document.referrer) return new URL(document.referrer).origin;
  } catch {
    // unreadable referrer: fall through
  }
  return "unknown";
}

function widgetHeaders({ widgetKey, parent }: WidgetAuth): Record<string, string> {
  const headers: Record<string, string> = { "X-Widget-Key": widgetKey };
  if (parent) headers["X-Embed-Parent"] = parent;
  return headers;
}

async function failure(response: Response): Promise<ApiError> {
  const data: unknown = await response.json().catch(() => null);
  const detail =
    data && typeof data === "object" && "detail" in data && typeof data.detail === "string"
      ? data.detail
      : `Request failed with status ${response.status}`;
  return new ApiError(response.status, detail, data);
}

export async function widgetGet<T>(path: string, auth: WidgetAuth): Promise<T> {
  const response = await fetch(`${API_URL}/public${path}`, { headers: widgetHeaders(auth) });
  if (!response.ok) throw await failure(response);
  return (await response.json()) as T;
}

/** PUT / DELETE a public resource; resolves with the JSON body (null for 204 No Content). */
export async function widgetSend<T>(
  method: "PUT" | "DELETE",
  path: string,
  auth: WidgetAuth,
  body?: unknown,
): Promise<T | null> {
  const response = await fetch(`${API_URL}/public${path}`, {
    method,
    headers: { ...widgetHeaders(auth), "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) throw await failure(response);
  return response.status === 204 ? null : ((await response.json()) as T);
}

/** Starts a streamed answer; the caller reads the events with readSSE. */
export async function widgetStream(
  path: string,
  body: unknown,
  auth: WidgetAuth,
  signal: AbortSignal,
): Promise<Response> {
  const response = await fetch(`${API_URL}/public${path}`, {
    method: "POST",
    headers: { ...widgetHeaders(auth), "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok) throw await failure(response);
  return response;
}

// ---------- the visitor's browser storage ----------
// In an iframe on another website, browsers may block storage (third-party rules):
// then the chat still works, it just isn't remembered after a reload.

const memory = new Map<string, string>();

export const visitorStorage = {
  get(key: string): string | null {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return memory.get(key) ?? null;
    }
  },
  set(key: string, value: string) {
    try {
      window.localStorage.setItem(key, value);
    } catch {
      memory.set(key, value);
    }
  },
  remove(key: string) {
    try {
      window.localStorage.removeItem(key);
    } catch {
      memory.delete(key);
    }
  },
};

/** An anonymous id for this browser: lets a visitor continue their own conversation. */
export function getVisitorId(): string {
  const existing = visitorStorage.get("support-copilot:visitor");
  if (existing && /^[A-Za-z0-9_-]{8,64}$/.test(existing)) return existing;
  const id = crypto.randomUUID();
  visitorStorage.set("support-copilot:visitor", id);
  return id;
}
