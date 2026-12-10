import type { Metadata } from "next";

import { AcceptInvitation } from "@/components/team/accept-invitation";

export const metadata: Metadata = { title: "Join workspace" };

// Outside (auth) and (dashboard): both guests and logged-in users can open it
export default async function InvitePage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        <AcceptInvitation token={token} />
      </div>
    </main>
  );
}
