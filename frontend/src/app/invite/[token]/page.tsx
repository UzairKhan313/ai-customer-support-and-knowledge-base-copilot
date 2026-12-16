import type { Metadata } from "next";
import { Suspense } from "react";

import { FullPageLoader } from "@/components/shared/full-page-loader";
import { AcceptInvitation } from "@/components/team/accept-invitation";

export const metadata: Metadata = { title: "Join workspace" };

// Outside (auth) and (dashboard): both guests and logged-in users can open it
export default function InvitePage({ params }: PageProps<"/invite/[token]">) {
  return (
    <main className="flex flex-1 items-center justify-center px-4 py-12">
      <div className="w-full max-w-sm">
        {/* The token is only known at request time → read it inside Suspense (cacheComponents) */}
        <Suspense fallback={<FullPageLoader />}>
          <InviteContent params={params} />
        </Suspense>
      </div>
    </main>
  );
}

async function InviteContent({ params }: Pick<PageProps<"/invite/[token]">, "params">) {
  const { token } = await params;
  return <AcceptInvitation token={token} />;
}