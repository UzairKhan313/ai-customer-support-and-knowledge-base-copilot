import { getAccessToken, setAccessToken } from "@/lib/auth-token";
import type { TokenResponse } from "@/types/api";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000/api/v1";

// On these endpoints a 401 means "wrong credentials / no session", not "token expired",
// so we must NOT try to refresh and retry.
const NO_REFRESH_PATHS = ["/auth/login", "/auth/signup", "/auth/refresh", "/auth/logout"];

/** Error thrown for any non-2xx response, carrying the HTTP status and body. */
export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public data?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type RequestOptions = Omit<RequestInit, "body" | "headers"> & {
  body?: unknown; // plain object (sent as JSON) or FormData (file uploads)
  headers?: Record<string, string>;
};

/** Pull a readable message from a FastAPI error body ({"detail": "..."}). */
function getErrorMessage(data: unknown, status: number): string {
  if (data && typeof data === "object" && "detail" in data && typeof data.detail === "string") {
    return data.detail;
  }
  return `Request failed with status ${status}`;
}

let refreshPromise: Promise<string | null> | null = null;

/**
 * Get a new access token using the httpOnly refresh cookie.
 * Concurrent callers share ONE request: two parallel refreshes would send the same
 * refresh token twice, which the backend treats as token theft (reuse detection, M10)
 * and would log the user out everywhere.
 */
/** Scopes a request to one organization (the backend checks membership, M16). */
export function orgHeaders(orgId: string): Record<string, string> {
  return { "X-Organization-Id": orgId };
}

export function refreshAccessToken(): Promise<string | null> {
  refreshPromise ??= (async () => {
    try {
      const res = await fetch(`${API_URL}/auth/refresh`, {
        method: "POST",
        credentials: "include",
      });
      const token = res.ok ? ((await res.json()) as TokenResponse).access_token : null;
      setAccessToken(token);
      return token;
    } catch {
      setAccessToken(null);
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export async function apiFetch<T>(
  path: string,
  options: RequestOptions = {},
  retryOnUnauthorized = true,
): Promise<T> {
  const { body, headers, ...init } = options;
  const token = getAccessToken();
  // File uploads: the browser sets "multipart/form-data; boundary=..." itself
  const isFormData = body instanceof FormData;

  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    credentials: "include", // send cookies (refresh token from M10)
    headers: {
      Accept: "application/json",
      ...(body !== undefined && !isFormData && { "Content-Type": "application/json" }),
      ...(token && { Authorization: `Bearer ${token}` }),
      ...headers,
    },
    body: body === undefined ? undefined : isFormData ? body : JSON.stringify(body),
  });

  // Access token missing/expired → refresh once, then retry the original request
  if (res.status === 401 && retryOnUnauthorized && !NO_REFRESH_PATHS.includes(path)) {
    const newToken = await refreshAccessToken();
    if (newToken) return apiFetch<T>(path, options, false);
  }

  // 204 No Content has no body; other bodies may not be JSON
  const data = res.status === 204 ? null : await res.json().catch(() => null);

  if (!res.ok) {
    throw new ApiError(res.status, getErrorMessage(data, res.status), data);
  }
  return data as T;
}

/**
 * POST that returns the raw Response, for Server-Sent Events (M36): the caller reads the
 * stream itself. Same auth as apiFetch: bearer token, one refresh + retry on 401.
 */
export async function apiStream(
  path: string,
  body: unknown,
  options: { headers?: Record<string, string>; signal?: AbortSignal } = {},
  retryOnUnauthorized = true,
): Promise<Response> {
  const token = getAccessToken();
  const res = await fetch(`${API_URL}${path}`, {
    method: "POST",
    credentials: "include",
    signal: options.signal,
    headers: {
      Accept: "text/event-stream",
      "Content-Type": "application/json",
      ...(token && { Authorization: `Bearer ${token}` }),
      ...options.headers,
    },
    body: JSON.stringify(body),
  });

  if (res.status === 401 && retryOnUnauthorized) {
    const newToken = await refreshAccessToken();
    if (newToken) return apiStream(path, body, options, false);
  }
  // Errors raised BEFORE the stream starts (404, 422...) are normal JSON responses
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new ApiError(res.status, getErrorMessage(data, res.status), data);
  }
  return res;
}

/** Shortcuts: api.get<User>("/auth/me"), api.post("/auth/login", { email, password }) */
export const api = {
  get: <T>(path: string, opts?: RequestOptions) => apiFetch<T>(path, { ...opts, method: "GET" }),
  post: <T>(path: string, body?: unknown, opts?: RequestOptions) =>
    apiFetch<T>(path, { ...opts, method: "POST", body }),
  put: <T>(path: string, body?: unknown, opts?: RequestOptions) =>
    apiFetch<T>(path, { ...opts, method: "PUT", body }),
  patch: <T>(path: string, body?: unknown, opts?: RequestOptions) =>
    apiFetch<T>(path, { ...opts, method: "PATCH", body }),
  delete: <T>(path: string, opts?: RequestOptions) =>
    apiFetch<T>(path, { ...opts, method: "DELETE" }),
};
