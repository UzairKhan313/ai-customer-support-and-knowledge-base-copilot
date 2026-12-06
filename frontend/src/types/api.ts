// Shapes of backend responses. Keep in sync with FastAPI schemas.
export type HealthResponse = {
  status: "ok" | "degraded";
  environment: string;
  db: "ok" | "error";
};