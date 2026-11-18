import { toQuery } from "./businesses";
import { apiRequest } from "./client";
import type {
  Appointment,
  AppointmentCreate,
  AppointmentEvent,
  AppointmentStatus,
  Availability,
  Customer,
  Page,
} from "./types";

export interface AvailabilityQuery {
  service_id: string;
  employee_id?: string;
  date_from?: string;
  days?: number;
}

export interface BusinessAppointmentFilters {
  date_from?: string;
  date_to?: string;
  employee_id?: string;
  status?: AppointmentStatus;
  sort?: "start_at" | "-start_at";
  limit?: number;
  offset?: number;
}

export const appointmentsApi = {
  availability: (businessId: string, q: AvailabilityQuery) =>
    apiRequest<Availability>(`/public/businesses/${businessId}/availability${toQuery(q)}`, {
      auth: false,
    }),
  /** `idempotencyKey` must stay the same when retrying the same booking (double click, retry). */
  book: (data: AppointmentCreate, idempotencyKey: string) =>
    apiRequest<Appointment>("/appointments", {
      method: "POST",
      body: data,
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  mine: (params: { scope: "upcoming" | "past"; limit?: number; offset?: number }) =>
    apiRequest<Page<Appointment>>(`/appointments${toQuery(params)}`),
  get: (id: string) => apiRequest<Appointment>(`/appointments/${id}`),
  events: (id: string) => apiRequest<AppointmentEvent[]>(`/appointments/${id}/events`),
  cancel: (id: string, reason?: string) =>
    apiRequest<Appointment>(`/appointments/${id}/cancel`, {
      method: "PATCH",
      body: { reason: reason || null },
    }),
  reschedule: (id: string, startAt: string) =>
    apiRequest<Appointment>(`/appointments/${id}/reschedule`, {
      method: "PATCH",
      body: { start_at: startAt },
    }),
  setStatus: (id: string, status: "CONFIRMED" | "COMPLETED" | "NO_SHOW") =>
    apiRequest<Appointment>(`/appointments/${id}/status`, { method: "PATCH", body: { status } }),
  forBusiness: (businessId: string, filters: BusinessAppointmentFilters) =>
    apiRequest<Page<Appointment>>(`/businesses/${businessId}/appointments${toQuery(filters)}`),
  customers: (businessId: string, params: { q?: string; limit?: number; offset?: number }) =>
    apiRequest<Page<Customer>>(`/businesses/${businessId}/customers${toQuery(params)}`),
  updateCustomer: (businessId: string, id: string, data: { notes?: string | null }) =>
    apiRequest<Customer>(`/businesses/${businessId}/customers/${id}`, {
      method: "PATCH",
      body: data,
    }),
};
