"use client";

import { useRouter } from "next/navigation";
import { type ReactNode, useEffect } from "react";

import { useAuth } from "@/components/auth/auth-provider";
import { FullPageLoader } from "@/components/shared/full-page-loader";
import { safeRedirectPath } from "@/lib/redirect";

/**
 * Wrap login/signup pages. Once the user is authenticated (already logged in,
 * or just logged in), send them to ?next=... or /dashboard.
 */
export function GuestOnly({ children }: { children: ReactNode }) {
  const { status } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "authenticated") {
      const next = new URLSearchParams(window.location.search).get("next");
      router.replace(safeRedirectPath(next));
    }
  }, [status, router]);

  if (status !== "unauthenticated") return <FullPageLoader />;
  return <>{children}</>;
}
