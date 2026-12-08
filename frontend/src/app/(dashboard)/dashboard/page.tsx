"use client";

import { LogOutIcon } from "lucide-react";
import { toast } from "sonner";

import { useAuth } from "@/components/auth/auth-provider";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

export default function DashboardPage() {
  const { user, logout } = useAuth();
  if (!user) return null; // RequireAuth guarantees a user; this satisfies TypeScript

  async function handleLogout() {
    await logout(); // RequireAuth then redirects to /login
    toast.success("You have been logged out");
  }

  return (
    <div className="grid gap-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold tracking-tight">
          Welcome, {user.full_name ?? user.email}
        </h1>
        <Button variant="outline" onPress={handleLogout}>
          <LogOutIcon />
          Log out
        </Button>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Your account</CardTitle>
          <CardDescription>Signed in with a secure session</CardDescription>
        </CardHeader>
        <CardContent className="grid gap-1 text-sm">
          <p>
            <span className="text-muted-foreground">Email:</span> {user.email}
          </p>
          <p>
            <span className="text-muted-foreground">Member since:</span>{" "}
            {new Date(user.created_at).toLocaleDateString()}
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
