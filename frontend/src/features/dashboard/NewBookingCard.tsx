import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { appointmentsApi } from "../../api/appointments";
import type { Customer, Slot } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { formatMoney } from "../../lib/money";
import { SlotPicker } from "../booking/SlotPicker";
import { hasRole, useDashboard } from "./BusinessContext";
import { useEmployees, useServices } from "./staffHooks";

const input = "w-full rounded-md px-3 py-2 text-sm ring-1 ring-slate-300";

/** Find a customer, or create a walk-in record (no account needed). */
function CustomerPicker({ onPick }: { onPick: (c: Customer) => void }) {
  const { business } = useDashboard();
  const queryClient = useQueryClient();
  const [q, setQ] = useState("");
  const [walkIn, setWalkIn] = useState({ full_name: "", email: "", phone: "" });
  const search = useQuery({
    queryKey: ["customers", business.id, q, 0],
    queryFn: () => appointmentsApi.customers(business.id, { q, limit: 8 }),
    enabled: q.length >= 2,
  });
  const create = useMutation({
    mutationFn: () =>
      appointmentsApi.createCustomer(business.id, {
        full_name: walkIn.full_name,
        email: walkIn.email || null,
        phone: walkIn.phone || null,
      }),
    onSuccess: (customer) => {
      void queryClient.invalidateQueries({ queryKey: ["customers", business.id] });
      onPick(customer);
    },
  });
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div className="space-y-2">
        <p className="text-sm font-medium">Existing customer</p>
        <input
          type="search"
          aria-label="Search customers"
          placeholder="Name, email or phone (2+ letters)"
          className={input}
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
        <ul className="divide-y divide-slate-100 text-sm">
          {search.data?.items.map((c) => (
            <li key={c.id} className="flex items-center justify-between py-1.5">
              <span>
                {c.full_name}
                <span className="ml-2 text-xs text-slate-500">{c.email ?? c.phone ?? ""}</span>
              </span>
              <button
                type="button"
                className="text-xs text-indigo-600 hover:underline"
                onClick={() => onPick(c)}
              >
                choose
              </button>
            </li>
          ))}
          {search.data?.total === 0 && <li className="py-1.5 text-slate-500">No match.</li>}
        </ul>
      </div>
      <form
        className="space-y-2"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <p className="text-sm font-medium">New walk-in customer</p>
        <input
          aria-label="Full name"
          placeholder="Full name"
          required
          maxLength={200}
          className={input}
          value={walkIn.full_name}
          onChange={(e) => setWalkIn({ ...walkIn, full_name: e.target.value })}
        />
        <input
          aria-label="Email"
          type="email"
          placeholder="Email (optional, for confirmations)"
          className={input}
          value={walkIn.email}
          onChange={(e) => setWalkIn({ ...walkIn, email: e.target.value })}
        />
        <input
          aria-label="Phone"
          placeholder="Phone (optional)"
          maxLength={32}
          className={input}
          value={walkIn.phone}
          onChange={(e) => setWalkIn({ ...walkIn, phone: e.target.value })}
        />
        {create.isError && <ErrorState error={create.error} />}
        <Button type="submit" variant="secondary" disabled={create.isPending}>
          Create and choose
        </Button>
      </form>
    </div>
  );
}

/** Staff book for a customer. STAFF only into their own calendar (enforced by the API too). */
export function NewBookingCard({ onClose }: { onClose: () => void }) {
  const { business, role } = useDashboard();
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const employees = useEmployees(business.id);
  const services = useServices(business.id);
  const [customer, setCustomer] = useState<Customer | null>(null);
  const [serviceId, setServiceId] = useState("");
  const [employeeId, setEmployeeId] = useState("");
  const [slot, setSlot] = useState<Slot | null>(null);
  const isAdmin = hasRole(role, "ADMIN");
  const ownEmployee = employees.data?.find((e) => e.user_id === user?.id);
  const effectiveEmployee = isAdmin ? employeeId : (ownEmployee?.id ?? "");
  const offered = services.data?.filter(
    (s) => s.is_active && (isAdmin || (ownEmployee?.service_ids ?? []).includes(s.id)),
  );
  const idempotencyKey = useMemo(
    () => crypto.randomUUID(),
    // eslint-disable-next-line react-hooks/exhaustive-deps -- new key when the request changes
    [customer?.id, serviceId, effectiveEmployee, slot?.start_at],
  );
  const book = useMutation({
    mutationFn: (start: string) =>
      appointmentsApi.bookOnBehalf(
        business.id,
        {
          customer_id: customer!.id,
          service_id: serviceId,
          employee_id: effectiveEmployee || null,
          start_at: start,
        },
        idempotencyKey,
      ),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["business-appointments"] });
      void queryClient.invalidateQueries({ queryKey: ["availability"] });
      onClose();
    },
    onError: () => void queryClient.invalidateQueries({ queryKey: ["availability"] }),
  });

  if (!isAdmin && employees.data && !ownEmployee) {
    return (
      <Card title="New booking">
        <p className="text-sm text-slate-600">
          You have no employee profile in this business, so you can't take bookings.
        </p>
      </Card>
    );
  }

  return (
    <Card
      title="New booking for a customer"
      actions={
        <Button variant="secondary" onClick={onClose}>
          Close
        </Button>
      }
    >
      <div className="space-y-5">
        {customer ? (
          <p className="text-sm">
            Customer: <strong>{customer.full_name}</strong>{" "}
            <button
              type="button"
              className="text-xs text-indigo-600 hover:underline"
              onClick={() => setCustomer(null)}
            >
              change
            </button>
          </p>
        ) : (
          <CustomerPicker onPick={setCustomer} />
        )}
        {customer && (
          <div className="grid gap-3 sm:grid-cols-2">
            <select
              aria-label="Service"
              className={input}
              value={serviceId}
              onChange={(e) => {
                setServiceId(e.target.value);
                setSlot(null);
              }}
            >
              <option value="">Choose a service…</option>
              {offered?.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} · {s.duration_minutes} min · {formatMoney(s.price, business.currency)}
                </option>
              ))}
            </select>
            {isAdmin ? (
              <select
                aria-label="Employee"
                className={input}
                value={employeeId}
                onChange={(e) => {
                  setEmployeeId(e.target.value);
                  setSlot(null);
                }}
              >
                <option value="">Any available employee</option>
                {employees.data
                  ?.filter((e) => e.is_active && (!serviceId || e.service_ids.includes(serviceId)))
                  .map((e) => (
                    <option key={e.id} value={e.id}>
                      {e.display_name}
                    </option>
                  ))}
              </select>
            ) : (
              <p className="self-center text-sm text-slate-600">
                With: <strong>{ownEmployee?.display_name}</strong> (your calendar)
              </p>
            )}
          </div>
        )}
        {customer && serviceId && (
          <SlotPicker
            businessId={business.id}
            serviceId={serviceId}
            employeeId={effectiveEmployee || undefined}
            selected={slot}
            onSelect={setSlot}
            staff
          />
        )}
        {customer && slot && (
          <div className="space-y-2">
            {book.isError && <ErrorState error={book.error} />}
            <Button disabled={book.isPending} onClick={() => book.mutate(slot.start_at)}>
              {book.isPending ? "Booking…" : "Book (confirmed)"}
            </Button>
          </div>
        )}
      </div>
    </Card>
  );
}
