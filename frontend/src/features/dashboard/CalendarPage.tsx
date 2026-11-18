import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { appointmentsApi } from "../../api/appointments";
import type { Appointment, AppointmentStatus } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import {
  addDaysISO,
  formatDay,
  formatTime,
  localDateKey,
  localMidnightUTC,
  mondayOf,
  todayIn,
} from "../../lib/time";
import { useDashboard } from "./BusinessContext";
import { useEmployees } from "./staffHooks";

const COLORS: Record<AppointmentStatus, string> = {
  PENDING: "border-amber-400 bg-amber-50",
  CONFIRMED: "border-emerald-500 bg-emerald-50",
  COMPLETED: "border-indigo-400 bg-indigo-50",
  NO_SHOW: "border-red-400 bg-red-50",
  CANCELLED: "border-slate-300 bg-slate-50 text-slate-400 line-through",
};

/** Week agenda: one column per local day in the business timezone. */
export function CalendarPage() {
  const { business } = useDashboard();
  const tz = business.timezone;
  const employees = useEmployees(business.id);
  const [monday, setMonday] = useState(() => mondayOf(todayIn(tz)));
  const [employeeId, setEmployeeId] = useState("");
  const [showCancelled, setShowCancelled] = useState(false);
  const filters = {
    date_from: localMidnightUTC(monday, tz),
    date_to: localMidnightUTC(addDaysISO(monday, 7), tz),
    employee_id: employeeId || undefined,
    sort: "start_at" as const,
  };
  const query = useQuery({
    queryKey: ["business-appointments", business.id, "calendar", filters],
    queryFn: () => appointmentsApi.forBusinessAll(business.id, filters),
  });
  const days = Array.from({ length: 7 }, (_, i) => addDaysISO(monday, i));
  const byDay = new Map<string, Appointment[]>(days.map((d) => [d, []]));
  for (const a of query.data?.items ?? []) {
    if (a.status === "CANCELLED" && !showCancelled) continue;
    byDay.get(localDateKey(a.start_at, tz))?.push(a);
  }
  const today = todayIn(tz);

  return (
    <div className="space-y-4">
      <PageHeader title="Calendar" subtitle={`Week view in ${tz}.`} />
      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" onClick={() => setMonday(addDaysISO(monday, -7))}>
          ← Previous
        </Button>
        <Button variant="secondary" onClick={() => setMonday(mondayOf(today))}>
          This week
        </Button>
        <Button variant="secondary" onClick={() => setMonday(addDaysISO(monday, 7))}>
          Next →
        </Button>
        <select
          aria-label="Employee"
          className="rounded-md px-2 py-1.5 text-sm ring-1 ring-slate-300"
          value={employeeId}
          onChange={(e) => setEmployeeId(e.target.value)}
        >
          <option value="">All employees</option>
          {employees.data?.map((e) => (
            <option key={e.id} value={e.id}>
              {e.display_name}
            </option>
          ))}
        </select>
        <label className="flex items-center gap-1 text-sm text-slate-600">
          <input
            type="checkbox"
            checked={showCancelled}
            onChange={(e) => setShowCancelled(e.target.checked)}
          />
          show cancelled
        </label>
      </div>
      {query.isPending && <Spinner />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
      {query.data?.truncated && (
        <p className="text-sm text-amber-700">Showing the first 500 appointments of this week.</p>
      )}
      {query.data && (
        <div className="grid gap-2 overflow-x-auto md:grid-cols-7">
          {days.map((day) => (
            <div
              key={day}
              className={`min-h-32 rounded-lg border p-2 ${day === today ? "border-indigo-400" : "border-slate-200"} bg-white`}
            >
              <p className="mb-2 text-xs font-semibold text-slate-600">
                {formatDay(localMidnightUTC(day, tz), tz)}
              </p>
              <ul className="space-y-1.5">
                {byDay.get(day)!.map((a) => (
                  <li
                    key={a.id}
                    className={`rounded border-l-4 px-1.5 py-1 text-xs ${COLORS[a.status]}`}
                    title={`${a.status}${a.paid ? " · paid" : ""}`}
                  >
                    <p className="font-medium">
                      {formatTime(a.start_at, tz)}–{formatTime(a.end_at, tz)}
                    </p>
                    <p>{a.service.name}</p>
                    <p className="text-slate-500">
                      {a.customer.name} · {a.employee.name}
                    </p>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
