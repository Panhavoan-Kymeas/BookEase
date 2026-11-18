import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { appointmentsApi } from "../../api/appointments";
import type { Appointment, AppointmentStatus } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Pagination } from "../../components/ui/Pagination";
import { Spinner } from "../../components/ui/Spinner";
import { addDaysISO, formatDateTime, localMidnightUTC, todayISO } from "../../lib/time";
import { StatusBadge } from "../appointments/StatusBadge";
import { hasRole, useDashboard } from "./BusinessContext";
import { NewBookingCard } from "./NewBookingCard";
import { useEmployees } from "./staffHooks";

const LIMIT = 25;
const STATUSES: AppointmentStatus[] = ["PENDING", "CONFIRMED", "CANCELLED", "COMPLETED", "NO_SHOW"];

function Actions({ appointment, canManage }: { appointment: Appointment; canManage: boolean }) {
  const queryClient = useQueryClient();
  const onSuccess = () => queryClient.invalidateQueries({ queryKey: ["business-appointments"] });
  const setStatus = useMutation({
    mutationFn: (s: "CONFIRMED" | "COMPLETED" | "NO_SHOW") =>
      appointmentsApi.setStatus(appointment.id, s),
    onSuccess,
  });
  const cancel = useMutation({
    mutationFn: () => appointmentsApi.cancel(appointment.id, "Cancelled by the business"),
    onSuccess,
  });
  if (!canManage) return null;
  const started = new Date(appointment.start_at) <= new Date();
  const link = "text-xs text-indigo-600 hover:underline disabled:opacity-50";
  const busy = setStatus.isPending || cancel.isPending;
  const error = setStatus.error ?? cancel.error;
  return (
    <div className="flex flex-wrap gap-2">
      {appointment.status === "PENDING" && (
        <button
          type="button"
          className={link}
          disabled={busy}
          onClick={() => setStatus.mutate("CONFIRMED")}
        >
          confirm
        </button>
      )}
      {appointment.status === "CONFIRMED" && started && (
        <>
          <button
            type="button"
            className={link}
            disabled={busy}
            onClick={() => setStatus.mutate("COMPLETED")}
          >
            complete
          </button>
          <button
            type="button"
            className={link}
            disabled={busy}
            onClick={() => setStatus.mutate("NO_SHOW")}
          >
            no-show
          </button>
        </>
      )}
      {(appointment.status === "PENDING" || appointment.status === "CONFIRMED") && (
        <button
          type="button"
          className="text-xs text-red-600 hover:underline"
          disabled={busy}
          onClick={() => window.confirm("Cancel this appointment?") && cancel.mutate()}
        >
          cancel
        </button>
      )}
      {error && <span className="text-xs text-red-600">{error.message}</span>}
    </div>
  );
}

export function AppointmentsPage() {
  const { business, role } = useDashboard();
  const { user } = useAuth();
  const employees = useEmployees(business.id);
  const [from, setFrom] = useState(todayISO());
  const [days, setDays] = useState(7);
  const [employeeId, setEmployeeId] = useState("");
  const [status, setStatus] = useState<AppointmentStatus | "">("");
  const [offset, setOffset] = useState(0);
  const [booking, setBooking] = useState(false);
  const filters = {
    date_from: localMidnightUTC(from, business.timezone),
    date_to: localMidnightUTC(addDaysISO(from, days), business.timezone),
    employee_id: employeeId || undefined,
    status: status || undefined,
    limit: LIMIT,
    offset,
  };
  const query = useQuery({
    queryKey: ["business-appointments", business.id, filters],
    queryFn: () => appointmentsApi.forBusiness(business.id, filters),
  });
  const myEmployeeIds = new Set(
    employees.data?.filter((e) => e.user_id === user?.id).map((e) => e.id),
  );
  const isAdmin = hasRole(role, "ADMIN");
  const input = "rounded-md px-2 py-1.5 text-sm ring-1 ring-slate-300";
  const reset =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v);
      setOffset(0);
    };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Appointments"
        subtitle={`Dates and times in ${business.timezone}.`}
        actions={!booking && <Button onClick={() => setBooking(true)}>New booking</Button>}
      />
      {booking && <NewBookingCard onClose={() => setBooking(false)} />}
      <div className="flex flex-wrap items-end gap-2">
        <input
          type="date"
          aria-label="From"
          className={input}
          value={from}
          onChange={(e) => reset(setFrom)(e.target.value)}
        />
        <select
          aria-label="Range"
          className={input}
          value={days}
          onChange={(e) => reset(setDays)(Number(e.target.value))}
        >
          <option value={1}>1 day</option>
          <option value={7}>7 days</option>
          <option value={31}>31 days</option>
        </select>
        <select
          aria-label="Employee"
          className={input}
          value={employeeId}
          onChange={(e) => reset(setEmployeeId)(e.target.value)}
        >
          <option value="">All employees</option>
          {employees.data?.map((e) => (
            <option key={e.id} value={e.id}>
              {e.display_name}
            </option>
          ))}
        </select>
        <select
          aria-label="Status"
          className={input}
          value={status}
          onChange={(e) => reset(setStatus)(e.target.value as AppointmentStatus | "")}
        >
          <option value="">Any status</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </div>
      {query.isPending && <Spinner />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
      {query.data?.total === 0 && <EmptyState title="No appointments in this range" />}
      {query.data && query.data.total > 0 && (
        <>
          <table className="w-full rounded-lg bg-white text-left text-sm shadow-sm">
            <thead className="text-slate-500">
              <tr>
                <th className="p-3">When</th>
                <th>Service</th>
                <th>Employee</th>
                <th>Customer</th>
                <th>Status</th>
                <th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {query.data.items.map((a) => (
                <tr key={a.id}>
                  <td className="p-3">{formatDateTime(a.start_at, business.timezone)}</td>
                  <td>{a.service.name}</td>
                  <td>{a.employee.name}</td>
                  <td>
                    {a.customer.name}
                    {a.customer_note && (
                      <p className="text-xs text-slate-500">“{a.customer_note}”</p>
                    )}
                  </td>
                  <td>
                    <StatusBadge status={a.status} />
                    {a.paid && <span className="ml-1 text-xs text-emerald-700">· paid</span>}
                  </td>
                  <td className="pr-3">
                    <Actions
                      appointment={a}
                      canManage={isAdmin || myEmployeeIds.has(a.employee.id)}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination total={query.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
        </>
      )}
    </div>
  );
}
