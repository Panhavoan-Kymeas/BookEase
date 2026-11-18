import { apiRequest } from "./client";

export type CheckStatus = "ok" | "unavailable";

export interface Readiness {
  status: CheckStatus;
  checks: Record<string, CheckStatus>;
}

/** Readiness returns 503 with the same body shape when a dependency is down. */
export function getReadiness(): Promise<Readiness> {
  return apiRequest<Readiness>("/health/ready", { acceptStatuses: [503] });
}
