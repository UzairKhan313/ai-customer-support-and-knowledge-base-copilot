"use client";

import { BotIcon, UploadIcon, UsersIcon } from "lucide-react";
import Link from "next/link";

import { useAuth } from "@/components/auth/auth-provider";
import { PageHeader } from "@/components/dashboard/page-header";
import { useCurrentOrg } from "@/components/org/org-provider";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ROLE_LABELS } from "@/lib/roles";

const GETTING_STARTED = [
  {
    href: "/knowledge-base",
    title: "Upload your knowledge",
    description: "Add PDFs, Word documents and website pages.",
    icon: UploadIcon,
  },
  {
    href: "/assistants",
    title: "Create an assistant",
    description: "Customize its name, tone and welcome message.",
    icon: BotIcon,
  },
  {
    href: "/settings/team",
    title: "Invite your team",
    description: "Give teammates access to this workspace.",
    icon: UsersIcon,
  },
];

export default function DashboardPage() {
  const { user } = useAuth();
  const { currentOrg } = useCurrentOrg();
  if (!user) return null; // RequireAuth guarantees a user; this satisfies TypeScript

  return (
    <>
      <PageHeader
        title={`Welcome, ${user.full_name ?? user.email}`}
        description={`You're in ${currentOrg.name} as ${ROLE_LABELS[currentOrg.role].toLowerCase()}.`}
      />

      <h2 className="mb-3 text-sm font-medium text-muted-foreground">Get started</h2>
      <div className="grid gap-4 sm:grid-cols-3">
        {GETTING_STARTED.map(({ href, title, description, icon: Icon }) => (
          <Link key={href} href={href} className="group rounded-xl">
            <Card className="h-full transition-shadow group-hover:ring-foreground/25">
              <CardHeader>
                <Icon className="mb-2 size-5 text-muted-foreground" />
                <CardTitle>{title}</CardTitle>
                <CardDescription>{description}</CardDescription>
              </CardHeader>
            </Card>
          </Link>
        ))}
      </div>
    </>
  );
}
