import { toQuery } from "./businesses";
import { apiRequest } from "./client";
import type {
  Appointment,
  AppointmentCreate,
  AppointmentEvent,
  AppointmentStatus,
  Availability,
  Customer,
  CustomerCreate,
  Page,
  StaffAppointmentCreate,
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
  /** Staff view: no online minimum notice (walk-ins), so it matches what staff booking accepts. */
  staffAvailability: (businessId: string, q: AvailabilityQuery) =>
    apiRequest<Availability>(`/businesses/${businessId}/availability${toQuery(q)}`),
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
  /** Staff books for a customer record (walk-in / phone); always CONFIRMED. */
  bookOnBehalf: (businessId: string, data: StaffAppointmentCreate, idempotencyKey: string) =>
    apiRequest<Appointment>(`/businesses/${businessId}/appointments`, {
      method: "POST",
      body: data,
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  forBusiness: (businessId: string, filters: BusinessAppointmentFilters) =>
    apiRequest<Page<Appointment>>(`/businesses/${businessId}/appointments${toQuery(filters)}`),
  /** All appointments in a range (pages of 100, capped) — for calendar/agenda views. */
  forBusinessAll: async (
    businessId: string,
    filters: Omit<BusinessAppointmentFilters, "limit" | "offset">,
    maxPages = 5,
  ): Promise<{ items: Appointment[]; truncated: boolean }> => {
    const items: Appointment[] = [];
    for (let page = 0; page < maxPages; page++) {
      const result = await apiRequest<Page<Appointment>>(
        `/businesses/${businessId}/appointments${toQuery({ ...filters, limit: 100, offset: page * 100 })}`,
      );
      items.push(...result.items);
      if (items.length >= result.total) return { items, truncated: false };
    }
    return { items, truncated: true };
  },
  customers: (businessId: string, params: { q?: string; limit?: number; offset?: number }) =>
    apiRequest<Page<Customer>>(`/businesses/${businessId}/customers${toQuery(params)}`),
  createCustomer: (businessId: string, data: CustomerCreate) =>
    apiRequest<Customer>(`/businesses/${businessId}/customers`, { method: "POST", body: data }),
  updateCustomer: (businessId: string, id: string, data: { notes?: string | null }) =>
    apiRequest<Customer>(`/businesses/${businessId}/customers/${id}`, {
      method: "PATCH",
      body: data,
    }),
};
