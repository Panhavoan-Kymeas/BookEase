import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useSearchParams } from "react-router";

import { appointmentsApi } from "../../api/appointments";
import type { Appointment, Slot } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Pagination } from "../../components/ui/Pagination";
import { Spinner } from "../../components/ui/Spinner";
import { formatMoney } from "../../lib/money";
import { formatDateTime } from "../../lib/time";
import { SlotPicker } from "../booking/SlotPicker";
import { PayPanel } from "./PayPanel";
import { StatusBadge } from "./StatusBadge";

const LIMIT = 10;

function AppointmentItem({ appointment }: { appointment: Appointment }) {
  const queryClient = useQueryClient();
  const [rescheduling, setRescheduling] = useState(false);
  const [paying, setPaying] = useState(false);
  const [slot, setSlot] = useState<Slot | null>(null);
  const refresh = () => queryClient.invalidateQueries({ queryKey: ["my-appointments"] });
  const cancel = useMutation({
    mutationFn: () => appointmentsApi.cancel(appointment.id),
    onSuccess: refresh,
  });
  const reschedule = useMutation({
    mutationFn: (start: string) => appointmentsApi.reschedule(appointment.id, start),
    onSuccess: () => {
      setRescheduling(false);
      void refresh();
    },
  });
  const active = appointment.status === "PENDING" || appointment.status === "CONFIRMED";
  const payable = !appointment.paid && (active || appointment.status === "COMPLETED");
  const tz = appointment.business_timezone;

  return (
    <li className="space-y-2 px-4 py-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="font-medium">
            {appointment.service.name} · {appointment.business.name}
          </p>
          <p className="text-sm text-slate-600">
            {formatDateTime(appointment.start_at, tz)} ({tz}) with {appointment.employee.name} ·{" "}
            {formatMoney(appointment.price, appointment.currency)}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={appointment.status} />
          {appointment.paid && (
            <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">
              Paid
            </span>
          )}
          {payable && (
            <Button variant="secondary" onClick={() => setPaying(!paying)}>
              Pay
            </Button>
          )}
          {active && (
            <>
              <Button variant="secondary" onClick={() => setRescheduling(!rescheduling)}>
                Reschedule
              </Button>
              <Button
                variant="secondary"
                disabled={cancel.isPending}
                onClick={() => window.confirm("Cancel this appointment?") && cancel.mutate()}
              >
                Cancel
              </Button>
            </>
          )}
        </div>
      </div>
      {cancel.isError && <ErrorState error={cancel.error} />}
      {paying && payable && <PayPanel appointment={appointment} onDone={() => setPaying(false)} />}
      {active && appointment.paid && (
        <p className="text-xs text-slate-500">Cancelling refunds the payment automatically.</p>
      )}
      {rescheduling && (
        <div className="rounded-md bg-slate-50 p-3">
          <SlotPicker
            businessId={appointment.business.id}
            serviceId={appointment.service.id}
            employeeId={appointment.employee.id}
            selected={slot}
            onSelect={setSlot}
          />
          {reschedule.isError && <ErrorState error={reschedule.error} />}
          <Button
            className="mt-3"
            disabled={!slot || reschedule.isPending}
            onClick={() => slot && reschedule.mutate(slot.start_at)}
          >
            Move to selected time
          </Button>
        </div>
      )}
    </li>
  );
}

export function MyAppointmentsPage() {
  const [params] = useSearchParams();
  const [scope, setScope] = useState<"upcoming" | "past">("upcoming");
  const [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: ["my-appointments", scope, offset],
    queryFn: () => appointmentsApi.mine({ scope, limit: LIMIT, offset }),
  });

  return (
    <div className="space-y-6">
      <PageHeader title="My appointments" />
      {params.get("booked") && (
        <p className="rounded-md bg-emerald-50 p-3 text-sm text-emerald-800">
          Your appointment is booked.
        </p>
      )}
      <div className="flex gap-2">
        {(["upcoming", "past"] as const).map((s) => (
          <Button
            key={s}
            variant={scope === s ? "primary" : "secondary"}
            onClick={() => {
              setScope(s);
              setOffset(0);
            }}
          >
            {s === "upcoming" ? "Upcoming" : "Past"}
          </Button>
        ))}
      </div>
      {query.isPending && <Spinner />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
      {query.data?.total === 0 && <EmptyState title="No appointments" />}
      {query.data && query.data.total > 0 && (
        <>
          <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
            {query.data.items.map((a) => (
              <AppointmentItem key={a.id} appointment={a} />
            ))}
          </ul>
          <Pagination total={query.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
        </>
      )}
    </div>
  );
}
