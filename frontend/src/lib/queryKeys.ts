/** Central registry of TanStack Query keys, so mutations can invalidate precisely. */
import type { DiscoverParams } from "../api/businesses";

export const queryKeys = {
  health: {
    readiness: ["health", "readiness"] as const,
  },
  me: ["me"] as const,
  myBusinesses: ["me", "businesses"] as const,
  publicBusinesses: {
    all: ["public", "businesses"] as const,
    list: (params: DiscoverParams) => ["public", "businesses", "list", params] as const,
    detail: (id: string) => ["public", "businesses", id] as const,
  },
  business: {
    detail: (id: string) => ["businesses", id] as const,
    members: (id: string) => ["businesses", id, "members"] as const,
    invitations: (id: string) => ["businesses", id, "invitations"] as const,
    employees: (id: string) => ["businesses", id, "employees"] as const,
    employee: (id: string, employeeId: string) =>
      ["businesses", id, "employees", employeeId] as const,
    services: (id: string) => ["businesses", id, "services"] as const,
    weekly: (id: string, employeeId: string, kind: string) =>
      ["businesses", id, "employees", employeeId, kind] as const,
    exceptions: (id: string) => ["businesses", id, "exceptions"] as const,
  },
};
