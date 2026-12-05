import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router";

import { appointmentsApi } from "../../api/appointments";
import { employeesApi, servicesApi } from "../../api/staff";
import type { Slot } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { Initials } from "../../components/ui/Initials";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { formatMoney } from "../../lib/money";
import { formatDateTime } from "../../lib/time";
import { usePublicBusiness } from "../discovery/hooks";
import { SlotPicker } from "./SlotPicker";

/** Selectable option (service card, employee chip): highlighted when chosen. */
function optionClass(selected: boolean): string {
  return `rounded-lg border text-left transition-colors ${
    selected
      ? "border-indigo-600 bg-indigo-50 ring-1 ring-indigo-600"
      : "border-slate-200 bg-white hover:border-indigo-300"
  }`;
}

export function BookingPage() {
  const { businessId = "" } = useParams();
  const [params] = useSearchParams();
  const { status } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const business = usePublicBusiness(businessId);
  const services = useQuery({
    queryKey: ["public-services", businessId],
    queryFn: () => servicesApi.listPublic(businessId),
  });
  // Coming from a "Book" button on the profile preselects that service.
  const [serviceId, setServiceId] = useState(params.get("service") ?? "");
  const [employeeId, setEmployeeId] = useState("");
  const [slot, setSlot] = useState<Slot | null>(null);
  const [note, setNote] = useState("");
  const employees = useQuery({
    queryKey: ["public-employees", businessId, serviceId],
    queryFn: () => employeesApi.listPublic(businessId, serviceId),
    // Only for a service that exists (the id may come from the URL).
    enabled: Boolean(services.data?.some((s) => s.id === serviceId)),
  });
  // One key per distinct booking request: repeated submits of the same choice reuse it, so the
  // server replays the first result instead of booking twice.
  const idempotencyKey = useMemo(
    () => crypto.randomUUID(),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- regenerate when the request changes
    [serviceId, employeeId, slot?.start_at, note],
  );
  const book = useMutation({
    mutationFn: (start: string) =>
      appointmentsApi.book(
        {
          business_id: businessId,
          service_id: serviceId,
          start_at: start,
          employee_id: employeeId || null,
          customer_note: note || null,
        },
        idempotencyKey,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["my-appointments"] });
      navigate("/appointments?booked=1");
    },
    // The slot may have just been taken: refresh what is shown.
    onError: () => void queryClient.invalidateQueries({ queryKey: ["availability"] }),
  });

  if (business.isPending || services.isPending) return <Spinner />;
  if (business.isError) return <ErrorState error={business.error} />;
  if (services.isError) return <ErrorState error={services.error} />;

  const service = services.data.find((s) => s.id === serviceId);
  const { timezone, currency } = business.data;

  return (
    <div className="mx-auto max-w-3xl space-y-6">
      <PageHeader
        title={`Book at ${business.data.name}`}
        subtitle={`Times are shown in the business's timezone (${timezone}).`}
      />
      <Card title="1. Service">
        <div className="grid gap-3 sm:grid-cols-2">
          {services.data.map((s) => (
            <button
              key={s.id}
              type="button"
              aria-pressed={s.id === serviceId}
              className={`${optionClass(s.id === serviceId)} p-4`}
              onClick={() => {
                setServiceId(s.id);
                setEmployeeId("");
                setSlot(null);
              }}
            >
              <span className="block font-medium text-slate-900">{s.name}</span>
              {s.description && (
                <span className="mt-0.5 block text-sm text-slate-500">{s.description}</span>
              )}
              <span className="mt-1 block text-sm text-slate-600">
                {s.duration_minutes} min · {formatMoney(s.price, currency)}
              </span>
            </button>
          ))}
        </div>
      </Card>
      {service && (
        <Card title="2. Who">
          <div className="flex flex-wrap gap-2">
            {[{ id: "", display_name: "Any available" }, ...(employees.data ?? [])].map((e) => (
              <button
                key={e.id || "any"}
                type="button"
                aria-pressed={e.id === employeeId}
                className={`${optionClass(e.id === employeeId)} flex items-center gap-2 px-3 py-2 text-sm`}
                onClick={() => {
                  setEmployeeId(e.id);
                  setSlot(null);
                }}
              >
                {e.id && <Initials name={e.display_name} size="sm" />}
                {e.display_name}
              </button>
            ))}
          </div>
        </Card>
      )}
      {service && (
        <Card title="3. Time">
          <SlotPicker
            businessId={businessId}
            serviceId={serviceId}
            employeeId={employeeId || undefined}
            selected={slot}
            onSelect={setSlot}
          />
        </Card>
      )}
      {slot && service && (
        <Card title="4. Confirm">
          <p className="text-sm">
            <strong>{service.name}</strong> on{" "}
            <strong>{formatDateTime(slot.start_at, timezone)}</strong> ({timezone}) ·{" "}
            {formatMoney(service.price, currency)}
          </p>
          <textarea
            aria-label="Note for the business"
            placeholder="Note (optional)"
            value={note}
            maxLength={2000}
            onChange={(e) => setNote(e.target.value)}
            className="mt-3 w-full rounded-md px-3 py-2 text-sm ring-1 ring-slate-300"
          />
          {book.isError && (
            <div className="mt-2">
              <ErrorState error={book.error} />
            </div>
          )}
          <div className="mt-3">
            {status === "authenticated" ? (
              <Button onClick={() => book.mutate(slot.start_at)} disabled={book.isPending}>
                {book.isPending ? "Booking…" : "Book appointment"}
              </Button>
            ) : (
              <Link
                className="text-indigo-600 hover:underline"
                to={`/login?next=${encodeURIComponent(`/b/${businessId}/book`)}`}
              >
                Log in to book
              </Link>
            )}
          </div>
        </Card>
      )}
    </div>
  );
}
