// Which workspace is selected. Not a secret, so localStorage is fine here
// (it survives reloads; the backend still checks membership on every request).
const STORAGE_KEY = "activeOrganizationId";

export function getStoredOrgId(): string | null {
  if (typeof window === "undefined") return null;
  try {
    return window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return null; // storage can be blocked (privacy mode, iframes)
  }
}

export function setStoredOrgId(id: string | null): void {
  try {
    if (id) window.localStorage.setItem(STORAGE_KEY, id);
    else window.localStorage.removeItem(STORAGE_KEY);
  } catch {
    // ignore: the app still works, the choice just isn't remembered
  }
}
