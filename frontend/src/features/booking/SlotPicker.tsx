import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { appointmentsApi } from "../../api/appointments";
import type { Slot } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorState } from "../../components/ui/ErrorState";
import { Spinner } from "../../components/ui/Spinner";
import { addDaysISO, formatDay, formatTime, localDateKey, todayISO } from "../../lib/time";

const DAYS = 7;

interface Props {
  businessId: string;
  serviceId: string;
  employeeId?: string;
  selected: Slot | null;
  onSelect: (slot: Slot) => void;
  /** Business member booking on behalf of a customer: slots without the online minimum notice. */
  staff?: boolean;
}

/** A week of bookable start times, grouped by day in the business timezone. */
export function SlotPicker({
  businessId,
  serviceId,
  employeeId,
  selected,
  onSelect,
  staff = false,
}: Props) {
  const [from, setFrom] = useState(todayISO());
  const fetch = staff ? appointmentsApi.staffAvailability : appointmentsApi.availability;
  const query = useQuery({
    queryKey: [
      "availability",
      staff ? "staff" : "public",
      businessId,
      serviceId,
      employeeId ?? "any",
      from,
    ],
    queryFn: () =>
      fetch(businessId, {
        service_id: serviceId,
        employee_id: employeeId,
        date_from: from,
        days: DAYS,
      }),
    staleTime: 15_000,
  });

  const tz = query.data?.timezone ?? "UTC";
  const byDay = new Map<string, Slot[]>();
  for (const slot of query.data?.slots ?? []) {
    const key = localDateKey(slot.start_at, tz);
    byDay.set(key, [...(byDay.get(key) ?? []), slot]);
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Button
          variant="secondary"
          disabled={from <= todayISO()}
          onClick={() => setFrom(addDaysISO(from, -DAYS))}
        >
          ← Earlier
        </Button>
        <span className="text-sm text-slate-600">
          {from} → {addDaysISO(from, DAYS - 1)} ({tz})
        </span>
        <Button variant="secondary" onClick={() => setFrom(addDaysISO(from, DAYS))}>
          Later →
        </Button>
      </div>
      {query.isPending && <Spinner />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
      {query.data && byDay.size === 0 && (
        <p className="text-sm text-slate-500">No free times this week. Try later dates.</p>
      )}
      {[...byDay.entries()].map(([day, slots]) => (
        <div key={day}>
          <h3 className="mb-1 text-sm font-medium text-slate-700">
            {formatDay(slots[0]!.start_at, tz)}
          </h3>
          <div className="flex flex-wrap gap-2">
            {slots.map((slot) => {
              const active = selected?.start_at === slot.start_at;
              return (
                <button
                  key={slot.start_at}
                  type="button"
                  onClick={() => onSelect(slot)}
                  className={`rounded-md px-3 py-1.5 text-sm ring-1 ${
                    active
                      ? "bg-indigo-600 text-white ring-indigo-600"
                      : "bg-white ring-slate-300 hover:ring-indigo-400"
                  }`}
                >
                  {formatTime(slot.start_at, tz)}
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );
}
