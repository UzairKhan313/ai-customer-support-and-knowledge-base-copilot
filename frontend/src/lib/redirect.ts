/**
 * Only allow redirects to paths on OUR site.
 * Blocks "open redirect" attacks like /login?next=https://evil.com or //evil.com
 */
export function safeRedirectPath(next: string | null, fallback = "/dashboard"): string {
  if (!next || !next.startsWith("/") || next.startsWith("//")) return fallback;
  return next;
}
