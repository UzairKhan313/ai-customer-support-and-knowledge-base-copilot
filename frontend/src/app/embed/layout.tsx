import type { Metadata } from "next";
import { type ReactNode, Suspense } from "react";

export const metadata: Metadata = {
  title: "Chat",
  robots: { index: false, follow: false }, // one per assistant, inside other websites
};

// The website chat window (M47): no sidebar, no login. Suspense: the page reads the URL
// (assistant id and key), which with cacheComponents is only known at request time.
export default function EmbedLayout({ children }: { children: ReactNode }) {
  return <Suspense fallback={<div className="h-dvh" />}>{children}</Suspense>;
}
