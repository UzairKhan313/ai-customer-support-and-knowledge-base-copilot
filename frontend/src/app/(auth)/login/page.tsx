import type { Metadata } from "next";

import { LoginForm } from "@/components/auth/login-form";

export const metadata: Metadata = { title: "Log in" };

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  // /login?email=... prefills the email (used after signup)
  const { email } = await searchParams;
  return <LoginForm defaultEmail={typeof email === "string" ? email : ""} />;
}
