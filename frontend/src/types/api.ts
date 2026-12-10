// Shapes of backend responses. Keep in sync with FastAPI schemas.
export type HealthResponse = {
  status: "ok" | "degraded";
  environment: string;
  db: "ok" | "error";
};

export type User = {
  id: string;
  email: string;
  full_name: string | null;
  is_active: boolean;
  created_at: string;
};

export type TokenResponse = {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
};

export type MemberRole = "owner" | "admin" | "member";
export type AssignableRole = Exclude<MemberRole, "owner">;

/** An organization (workspace) + the current user's role in it. */
export type Organization = {
  id: string;
  name: string;
  slug: string;
  created_at: string;
  role: MemberRole;
};

export type Member = {
  user_id: string;
  email: string;
  full_name: string | null;
  role: MemberRole;
  joined_at: string;
};

export type Invitation = {
  id: string;
  email: string;
  role: MemberRole;
  expires_at: string;
  created_at: string;
};

export type InvitationCreated = Invitation & { invite_url: string };
