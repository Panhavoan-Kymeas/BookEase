import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { appointmentsApi } from "../../api/appointments";
import { employeesApi, servicesApi } from "../../api/staff";
import type { Slot } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { formatMoney } from "../../lib/money";
import { formatDateTime } from "../../lib/time";
import { usePublicBusiness } from "../discovery/hooks";
import { SlotPicker } from "./SlotPicker";

const selectClass = "w-full rounded-md px-3 py-2 text-sm ring-1 ring-slate-300";

export function BookingPage() {
  const { businessId = "" } = useParams();
  const { status } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const business = usePublicBusiness(businessId);
  const services = useQuery({
    queryKey: ["public-services", businessId],
    queryFn: () => servicesApi.listPublic(businessId),
  });
  const [serviceId, setServiceId] = useState("");
  const [employeeId, setEmployeeId] = useState("");
  const [slot, setSlot] = useState<Slot | null>(null);
  const [note, setNote] = useState("");
  const employees = useQuery({
    queryKey: ["public-employees", businessId, serviceId],
    queryFn: () => employeesApi.listPublic(businessId, serviceId),
    enabled: Boolean(serviceId),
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
    <div className="space-y-6">
      <PageHeader title={`Book at ${business.data.name}`} />
      <Card title="1. Service">
        <select
          aria-label="Service"
          className={selectClass}
          value={serviceId}
          onChange={(e) => {
            setServiceId(e.target.value);
            setEmployeeId("");
            setSlot(null);
          }}
        >
          <option value="">Choose a service…</option>
          {services.data.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name} · {s.duration_minutes} min · {formatMoney(s.price, currency)}
            </option>
          ))}
        </select>
      </Card>
      {serviceId && (
        <Card title="2. Employee">
          <select
            aria-label="Employee"
            className={selectClass}
            value={employeeId}
            onChange={(e) => {
              setEmployeeId(e.target.value);
              setSlot(null);
            }}
          >
            <option value="">Any available employee</option>
            {employees.data?.map((e) => (
              <option key={e.id} value={e.id}>
                {e.display_name}
              </option>
            ))}
          </select>
        </Card>
      )}
      {serviceId && (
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
