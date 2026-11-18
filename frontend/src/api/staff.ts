import { toQuery } from "./businesses";
import { apiRequest } from "./client";
import type {
  AvailabilityException,
  Employee,
  EmployeeCreate,
  EmployeePublic,
  EmployeeUpdate,
  ExceptionCreate,
  Invitation,
  InvitationCreated,
  Member,
  MemberRole,
  Page,
  Service,
  ServiceCreate,
  ServicePublic,
  ServiceUpdate,
  WeeklyInterval,
} from "./types";

const base = (businessId: string) => `/businesses/${businessId}`;

export const employeesApi = {
  list: (b: string) => apiRequest<Employee[]>(`${base(b)}/employees`),
  get: (b: string, id: string) => apiRequest<Employee>(`${base(b)}/employees/${id}`),
  create: (b: string, data: EmployeeCreate) =>
    apiRequest<Employee>(`${base(b)}/employees`, { method: "POST", body: data }),
  update: (b: string, id: string, data: EmployeeUpdate) =>
    apiRequest<Employee>(`${base(b)}/employees/${id}`, { method: "PATCH", body: data }),
  setServices: (b: string, id: string, serviceIds: string[]) =>
    apiRequest<Employee>(`${base(b)}/employees/${id}/services`, {
      method: "PUT",
      body: { service_ids: serviceIds },
    }),
  listPublic: (b: string, serviceId?: string) =>
    apiRequest<EmployeePublic[]>(
      `/public/businesses/${b}/employees${toQuery({ service_id: serviceId })}`,
      { auth: false },
    ),
};

export const servicesApi = {
  list: (b: string) => apiRequest<Service[]>(`${base(b)}/services`),
  create: (b: string, data: ServiceCreate) =>
    apiRequest<Service>(`${base(b)}/services`, { method: "POST", body: data }),
  update: (b: string, id: string, data: ServiceUpdate) =>
    apiRequest<Service>(`${base(b)}/services/${id}`, { method: "PATCH", body: data }),
  listPublic: (b: string) =>
    apiRequest<ServicePublic[]>(`/public/businesses/${b}/services`, { auth: false }),
};

export type WeeklyKind = "working-hours" | "breaks";

export interface ExceptionFilters {
  employee_id?: string;
  date_from?: string;
  date_to?: string;
  limit?: number;
  offset?: number;
}

export const schedulesApi = {
  weekly: (b: string, employeeId: string, kind: WeeklyKind) =>
    apiRequest<WeeklyInterval[]>(`${base(b)}/employees/${employeeId}/${kind}`),
  replaceWeekly: (b: string, employeeId: string, kind: WeeklyKind, intervals: WeeklyInterval[]) =>
    apiRequest<WeeklyInterval[]>(`${base(b)}/employees/${employeeId}/${kind}`, {
      method: "PUT",
      body: { intervals },
    }),
  exceptions: (b: string, filters: ExceptionFilters) =>
    apiRequest<Page<AvailabilityException>>(
      `${base(b)}/availability-exceptions${toQuery(filters)}`,
    ),
  createException: (b: string, data: ExceptionCreate) =>
    apiRequest<AvailabilityException>(`${base(b)}/availability-exceptions`, {
      method: "POST",
      body: data,
    }),
  deleteException: (b: string, id: string) =>
    apiRequest<void>(`${base(b)}/availability-exceptions/${id}`, { method: "DELETE" }),
};

export const invitationsApi = {
  list: (b: string) => apiRequest<Invitation[]>(`${base(b)}/invitations`),
  create: (b: string, data: { email: string; role: MemberRole; employee_id?: string | null }) =>
    apiRequest<InvitationCreated>(`${base(b)}/invitations`, { method: "POST", body: data }),
  revoke: (b: string, id: string) =>
    apiRequest<void>(`${base(b)}/invitations/${id}`, { method: "DELETE" }),
  accept: (token: string) =>
    apiRequest<Member>("/invitations/accept", { method: "POST", body: { token } }),
};
