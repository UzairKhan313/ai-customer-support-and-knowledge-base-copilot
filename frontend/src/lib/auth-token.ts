// The access token lives ONLY in memory (a module variable), never in localStorage:
// injected JavaScript (XSS) can read localStorage, but it can't reach this variable
// as easily, and the token disappears when the tab closes. After a page reload we
// get a fresh one from /auth/refresh using the httpOnly cookie.

type Listener = (token: string | null) => void;

let accessToken: string | null = null;
const listeners = new Set<Listener>();

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
  listeners.forEach((listener) => listener(token));
}

/** Subscribe to token changes (e.g. session expired). Returns an unsubscribe function. */
export function onAccessTokenChange(listener: Listener): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}
