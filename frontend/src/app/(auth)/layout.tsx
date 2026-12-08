import type { ReactNode } from "react";

import { GuestOnly } from "@/components/auth/guest-only";

export default function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <GuestOnly>{children}</GuestOnly>
      </div>
    </main>
  );
}
