"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { CheckIcon, CopyIcon, MailIcon } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { toast } from "sonner";

import { NativeSelect } from "@/components/shared/native-select";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useCreateInvitation } from "@/hooks/use-team";
import { ApiError } from "@/lib/api";
import { applyServerValidationErrors } from "@/lib/form-errors";
import { type InviteValues, inviteSchema } from "@/lib/validations/org";

export function InviteMemberCard({ orgId }: { orgId: string }) {
  const createInvitation = useCreateInvitation(orgId);
  const [inviteUrl, setInviteUrl] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<InviteValues>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { email: "", role: "member" },
  });

  const onSubmit = handleSubmit(async (values) => {
    try {
      const invitation = await createInvitation.mutateAsync(values);
      setInviteUrl(invitation.invite_url);
      reset();
      toast.success(`Invite link created for ${invitation.email}`);
    } catch (error) {
      if (applyServerValidationErrors(error, setError)) return;
      if (error instanceof ApiError && error.status === 409) {
        setError("email", { message: error.message }); // already a member
        return;
      }
      toast.error("Could not create the invitation");
    }
  });

  return (
    <Card>
      <CardHeader>
        <CardTitle>Invite a team member</CardTitle>
        <CardDescription>
          Create an invite link and send it to them. It works once, only for that email, for 7
          days.
        </CardDescription>
      </CardHeader>
      <CardContent className="grid gap-4">
        <form onSubmit={onSubmit} noValidate className="flex flex-wrap items-start gap-2">
          <div className="grid min-w-56 flex-1 gap-1">
            <Input
              type="email"
              aria-label="Email address"
              placeholder="teammate@company.com"
              aria-invalid={!!errors.email}
              {...register("email")}
            />
            {errors.email && (
              <p role="alert" className="text-sm text-destructive">
                {errors.email.message}
              </p>
            )}
          </div>
          <NativeSelect aria-label="Role" {...register("role")}>
            <option value="member">Member</option>
            <option value="admin">Admin</option>
          </NativeSelect>
          <Button type="submit" isDisabled={isSubmitting}>
            <MailIcon />
            {isSubmitting ? "Creating…" : "Create invite"}
          </Button>
        </form>

        {inviteUrl && <InviteLink url={inviteUrl} />}
      </CardContent>
    </Card>
  );
}

function InviteLink({ url }: { url: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error("Copy failed. Select the link and copy it manually.");
    }
  }

  return (
    <div className="grid gap-2 rounded-lg border bg-muted/40 p-3">
      <p className="text-sm font-medium">Invite link (shown only once, copy it now)</p>
      <div className="flex gap-2">
        <Input
          readOnly
          value={url}
          aria-label="Invite link"
          className="font-mono text-xs"
          onFocus={(event) => event.target.select()}
        />
        <Button variant="outline" onPress={copy}>
          {copied ? <CheckIcon /> : <CopyIcon />}
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
    </div>
  );
}
