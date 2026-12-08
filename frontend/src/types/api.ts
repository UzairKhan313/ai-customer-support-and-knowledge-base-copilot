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
