import { toQuery } from "./businesses";
import { apiRequest } from "./client";
import type { Page, Payment, PaymentStatus, RevenueReport, SummaryReport } from "./types";

/** Simulated test cards accepted by the backend (no real money moves). */
export const TEST_CARDS = [
  { token: "tok_success", label: "Test card — payment succeeds" },
  { token: "tok_decline", label: "Test card — declined" },
] as const;

export interface BusinessPaymentFilters {
  date_from?: string;
  date_to?: string;
  status?: PaymentStatus;
  limit?: number;
  offset?: number;
}

export const paymentsApi = {
  pay: (appointmentId: string, cardToken: string, idempotencyKey: string) =>
    apiRequest<Payment>("/payments", {
      method: "POST",
      body: { appointment_id: appointmentId, card_token: cardToken },
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  mine: (params: { limit?: number; offset?: number }) =>
    apiRequest<Page<Payment>>(`/payments${toQuery(params)}`),
  forBusiness: (businessId: string, filters: BusinessPaymentFilters) =>
    apiRequest<Page<Payment>>(`/businesses/${businessId}/payments${toQuery(filters)}`),
  refund: (businessId: string, paymentId: string) =>
    apiRequest<Payment>(`/businesses/${businessId}/payments/${paymentId}/refund`, {
      method: "POST",
    }),
};

export const reportsApi = {
  summary: (businessId: string, dateFrom: string, dateTo: string) =>
    apiRequest<SummaryReport>(
      `/businesses/${businessId}/reports/summary${toQuery({ date_from: dateFrom, date_to: dateTo })}`,
    ),
  revenue: (
    businessId: string,
    dateFrom: string,
    dateTo: string,
    groupBy: "day" | "week" | "month",
  ) =>
    apiRequest<RevenueReport>(
      `/businesses/${businessId}/reports/revenue${toQuery({
        date_from: dateFrom,
        date_to: dateTo,
        group_by: groupBy,
      })}`,
    ),
};
