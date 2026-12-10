"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { toast } from "sonner";

import { useAuth } from "@/components/auth/auth-provider";
import { FullPageLoader } from "@/components/shared/full-page-loader";
import { Button, LinkButton } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { orgKeys, useAcceptInvitation } from "@/hooks/use-organizations";
import { setStoredOrgId } from "@/lib/active-org";
import { ApiError } from "@/lib/api";

export function AcceptInvitation({ token }: { token: string }) {
  const { status, user, logout } = useAuth();
  const router = useRouter();
  const queryClient = useQueryClient();
  const accept = useAcceptInvitation();

  // After login/signup, come back to this page
  const next = encodeURIComponent(`/invite/${token}`);

  async function handleAccept() {
    try {
      const org = await accept.mutateAsync(token);
      setStoredOrgId(org.id); // open the dashboard in the workspace just joined
      await queryClient.invalidateQueries({ queryKey: orgKeys.all });
      toast.success(`You joined ${org.name}`);
      router.push("/dashboard");
    } catch {
      // shown below via accept.error
    }
  }

  if (status === "loading") return <FullPageLoader />;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-xl">You&apos;re invited</CardTitle>
        <CardDescription>Join a workspace on AI Support Copilot.</CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        {status === "unauthenticated" ? (
          <>
            <p className="text-sm text-muted-foreground">
              Log in or create an account with the email address the invitation was sent to.
            </p>
            <div className="grid gap-2">
              <LinkButton href={`/login?next=${next}`} className="w-full">
                Log in
              </LinkButton>
              <LinkButton href={`/signup?next=${next}`} variant="outline" className="w-full">
                Create account
              </LinkButton>
            </div>
          </>
        ) : (
          <>
            <p className="text-sm">
              Signed in as <span className="font-medium">{user?.email}</span>
            </p>
            {accept.error && (
              <p role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
                {accept.error instanceof ApiError
                  ? accept.error.message
                  : "Something went wrong. Please try again."}
              </p>
            )}
            <Button className="w-full" isDisabled={accept.isPending} onPress={handleAccept}>
              {accept.isPending ? "Joining…" : "Join workspace"}
            </Button>
            <Button variant="ghost" className="w-full" onPress={() => logout()}>
              Use a different account
            </Button>
          </>
        )}
      </CardContent>
    </Card>
  );
}
