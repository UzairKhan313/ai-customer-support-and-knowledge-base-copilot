"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { ReactQueryDevtools } from "@tanstack/react-query-devtools";
import { useRouter } from "next/navigation";
import { type ReactNode, useState, useSyncExternalStore } from "react";
import { RouterProvider } from "react-aria-components";

import { AuthProvider } from "@/components/auth/auth-provider";

// The website chat window (/embed, M47) runs inside customers' sites: no dev tools there
const neverChanges = () => () => {};
const isEmbedPage = () => window.location.pathname.startsWith("/embed/");

export function Providers({ children }: { children: ReactNode }) {
  const router = useRouter();
  const embedded = useSyncExternalStore(neverChanges, isEmbedPage, () => true);
  // useState ensures one QueryClient per browser session (not re-created on every render)
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            staleTime: 60_000, // data counts as fresh for 1 min → no duplicate requests
            retry: 1, // retry a failed request once before showing an error
            refetchOnWindowFocus: false,
          },
        },
      }),
  );

  return (
    // RouterProvider: React Aria links (LinkButton) use Next.js navigation (no full page reload)
    <RouterProvider navigate={router.push}>
      <QueryClientProvider client={queryClient}>
        {/* AuthProvider sits inside QueryClientProvider: logout clears the query cache */}
        <AuthProvider>{children}</AuthProvider>
        {!embedded && <ReactQueryDevtools initialIsOpen={false} />}
      </QueryClientProvider>
    </RouterProvider>
  );
}
