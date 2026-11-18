import { apiRequest } from "./client";
import type {
  Business,
  BusinessCreate,
  BusinessPublic,
  BusinessUpdate,
  Member,
  MemberRole,
  Page,
} from "./types";

export interface DiscoverParams {
  q?: string;
  city?: string;
  limit?: number;
  offset?: number;
}

export function toQuery(params: object): string {
  const search = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== "") search.set(key, String(value));
  }
  const query = search.toString();
  return query ? `?${query}` : "";
}

export const publicBusinessesApi = {
  list: (params: DiscoverParams) =>
    apiRequest<Page<BusinessPublic>>(`/public/businesses${toQuery(params)}`, { auth: false }),
  get: (id: string) => apiRequest<BusinessPublic>(`/public/businesses/${id}`, { auth: false }),
};

export const businessesApi = {
  create: (data: BusinessCreate) =>
    apiRequest<Business>("/businesses", { method: "POST", body: data }),
  get: (id: string) => apiRequest<Business>(`/businesses/${id}`),
  update: (id: string, data: BusinessUpdate) =>
    apiRequest<Business>(`/businesses/${id}`, { method: "PATCH", body: data }),
  members: (id: string) => apiRequest<Member[]>(`/businesses/${id}/members`),
  changeRole: (id: string, memberId: string, role: MemberRole) =>
    apiRequest<Member>(`/businesses/${id}/members/${memberId}`, {
      method: "PATCH",
      body: { role },
    }),
  removeMember: (id: string, memberId: string) =>
    apiRequest<void>(`/businesses/${id}/members/${memberId}`, { method: "DELETE" }),
};
