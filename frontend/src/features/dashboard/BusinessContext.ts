import { useOutletContext } from "react-router";

import type { Business, MemberRole } from "../../api/types";

export interface DashboardContext {
  business: Business;
  role: MemberRole;
}

const rank: Record<MemberRole, number> = { STAFF: 1, ADMIN: 2, OWNER: 3 };

/** UI-only convenience; the backend enforces every permission independently. */
export function hasRole(role: MemberRole, minimum: MemberRole): boolean {
  return rank[role] >= rank[minimum];
}

export function useDashboard(): DashboardContext {
  return useOutletContext<DashboardContext>();
}
