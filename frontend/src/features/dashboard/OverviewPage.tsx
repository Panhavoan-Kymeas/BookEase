import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";

import { appointmentsApi } from "../../api/appointments";
import { reportsApi } from "../../api/payments";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { formatMoney } from "../../lib/money";
import { addDaysISO, formatTime, localMidnightUTC, todayIn } from "../../lib/time";
import { StatusBadge } from "../appointments/StatusBadge";
import { hasRole, useDashboard } from "./BusinessContext";

function TodayCard() {
  const { business } = useDashboard();
  const tz = business.timezone;
  const today = todayIn(tz);
  const filters = {
    date_from: localMidnightUTC(today, tz),
    date_to: localMidnightUTC(addDaysISO(today, 1), tz),
    sort: "start_at" as const,
  };
  const query = useQuery({
    queryKey: ["business-appointments", business.id, "today", filters],
    queryFn: () => appointmentsApi.forBusinessAll(business.id, filters, 2),
  });
  const items = query.data?.items.filter((a) => a.status !== "CANCELLED") ?? [];
  return (
    <Card
      title={`Today (${today})`}
      actions={
        <Link to="calendar" className="text-sm text-indigo-600 hover:underline">
          Calendar →
        </Link>
      }
    >
      {query.isPending && <Spinner />}
      {query.isError && <ErrorState error={query.error} />}
      {query.data && items.length === 0 && (
        <p className="text-sm text-slate-500">No appointments today.</p>
      )}
      <ul className="divide-y divide-slate-100 text-sm">
        {items.map((a) => (
          <li key={a.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
            <span>
              <strong>{formatTime(a.start_at, tz)}</strong> {a.service.name} · {a.customer.name}{" "}
              <span className="text-slate-500">with {a.employee.name}</span>
            </span>
            <span className="flex items-center gap-1">
              <StatusBadge status={a.status} />
              {a.paid && <span className="text-xs text-emerald-700">paid</span>}
            </span>
          </li>
        ))}
      </ul>
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="rounded-md bg-slate-50 p-3">
      <p className="text-xs text-slate-500">{label}</p>
      <p className="text-xl font-semibold">{value}</p>
    </div>
  );
}

/** ADMIN+: next 7 days' bookings and utilization, last 30 days' (simulated) revenue. */
function ReportsCards() {
  const { business } = useDashboard();
  const today = todayIn(business.timezone);
  const week = useQuery({
    queryKey: ["reports", business.id, "summary", today],
    queryFn: () => reportsApi.summary(business.id, today, addDaysISO(today, 6)),
  });
  const revenue = useQuery({
    queryKey: ["reports", business.id, "revenue", today],
    queryFn: () => reportsApi.revenue(business.id, addDaysISO(today, -29), today, "week"),
  });
  return (
    <>
      <Card title="Next 7 days">
        {week.isPending && <Spinner />}
        {week.isError && <ErrorState error={week.error} />}
        {week.data && (
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <Stat label="Booked" value={week.data.total - (week.data.by_status.CANCELLED ?? 0)} />
              <Stat label="Pending" value={week.data.by_status.PENDING ?? 0} />
              <Stat label="Confirmed" value={week.data.by_status.CONFIRMED ?? 0} />
              <Stat label="Cancelled" value={week.data.by_status.CANCELLED ?? 0} />
            </div>
            <table className="w-full text-left text-sm">
              <thead className="text-slate-500">
                <tr>
                  <th className="py-1">Employee</th>
                  <th>Booked</th>
                  <th>Working</th>
                  <th>Utilization</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {week.data.by_employee.map((e) => (
                  <tr key={e.employee_id}>
                    <td className="py-1.5">{e.name}</td>
                    <td>{(e.booked_minutes / 60).toFixed(1)} h</td>
                    <td>{(e.working_minutes / 60).toFixed(1)} h</td>
                    <td>
                      {e.utilization === null || e.utilization === undefined ? (
                        <span className="text-slate-400">not scheduled</span>
                      ) : (
                        <span className="flex items-center gap-2">
                          <span className="h-2 w-24 rounded bg-slate-100">
                            <span
                              className="block h-2 rounded bg-indigo-500"
                              style={{ width: `${Math.min(100, e.utilization * 100)}%` }}
                            />
                          </span>
                          {Math.round(e.utilization * 100)}%
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <Card
        title="Revenue, last 30 days"
        actions={
          <Link to="payments" className="text-sm text-indigo-600 hover:underline">
            Payments →
          </Link>
        }
      >
        {revenue.isPending && <Spinner />}
        {revenue.isError && <ErrorState error={revenue.error} />}
        {revenue.data && (
          <div className="space-y-3">
            <Stat
              label="Net (simulated)"
              value={formatMoney(revenue.data.total_net, revenue.data.currency)}
            />
            {revenue.data.periods.length > 0 && (
              <table className="w-full text-left text-sm">
                <thead className="text-slate-500">
                  <tr>
                    <th className="py-1">Week of</th>
                    <th>Gross</th>
                    <th>Refunds</th>
                    <th>Net</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {revenue.data.periods.map((p) => (
                    <tr key={p.period_start}>
                      <td className="py-1.5">{p.period_start}</td>
                      <td>{formatMoney(p.gross, revenue.data.currency)}</td>
                      <td>{formatMoney(p.refunds, revenue.data.currency)}</td>
                      <td>{formatMoney(p.net, revenue.data.currency)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        )}
      </Card>
    </>
  );
}

export function OverviewPage() {
  const { business, role } = useDashboard();
  return (
    <div className="space-y-6">
      <PageHeader title="Overview" subtitle={`${business.name} · ${business.timezone}`} />
      <TodayCard />
      {hasRole(role, "ADMIN") && <ReportsCards />}
      <Card title="Booking settings">
        <dl className="grid grid-cols-2 gap-y-2 text-sm sm:grid-cols-4">
          <dt className="text-slate-500">Status</dt>
          <dd>{business.status}</dd>
          <dt className="text-slate-500">Slot interval</dt>
          <dd>{business.slot_interval_minutes} min</dd>
          <dt className="text-slate-500">Minimum notice</dt>
          <dd>{business.booking_min_notice_minutes} min</dd>
          <dt className="text-slate-500">Book ahead</dt>
          <dd>{business.booking_max_advance_days} days</dd>
          <dt className="text-slate-500">Cancellation notice</dt>
          <dd>{business.cancellation_notice_minutes} min</dd>
          <dt className="text-slate-500">Auto-confirm</dt>
          <dd>{business.auto_confirm_bookings ? "Yes" : "No"}</dd>
        </dl>
      </Card>
    </div>
  );
}
