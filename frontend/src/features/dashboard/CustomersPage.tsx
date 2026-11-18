import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { appointmentsApi } from "../../api/appointments";
import type { Customer } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Pagination } from "../../components/ui/Pagination";
import { Spinner } from "../../components/ui/Spinner";
import { useDashboard } from "./BusinessContext";

const LIMIT = 20;

function NotesEditor({ businessId, customer }: { businessId: string; customer: Customer }) {
  const queryClient = useQueryClient();
  const [notes, setNotes] = useState(customer.notes ?? "");
  const save = useMutation({
    mutationFn: () =>
      appointmentsApi.updateCustomer(businessId, customer.id, { notes: notes || null }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["customers", businessId] }),
  });
  return (
    <div className="mt-2 flex gap-2">
      <input
        aria-label={`Notes for ${customer.full_name}`}
        value={notes}
        placeholder="Internal notes"
        onChange={(e) => setNotes(e.target.value)}
        className="flex-1 rounded-md px-2 py-1 text-sm ring-1 ring-slate-300"
      />
      <Button variant="secondary" disabled={save.isPending} onClick={() => save.mutate()}>
        Save
      </Button>
    </div>
  );
}

export function CustomersPage() {
  const { business } = useDashboard();
  const [q, setQ] = useState("");
  const [offset, setOffset] = useState(0);
  const query = useQuery({
    queryKey: ["customers", business.id, q, offset],
    queryFn: () =>
      appointmentsApi.customers(business.id, { q: q || undefined, limit: LIMIT, offset }),
  });
  return (
    <div className="space-y-6">
      <PageHeader title="Customers" subtitle="Created automatically on first booking." />
      <input
        type="search"
        aria-label="Search customers"
        placeholder="Search name, email or phone"
        value={q}
        onChange={(e) => {
          setQ(e.target.value);
          setOffset(0);
        }}
        className="w-full max-w-md rounded-md px-3 py-2 text-sm ring-1 ring-slate-300"
      />
      {query.isPending && <Spinner />}
      {query.isError && <ErrorState error={query.error} />}
      {query.data?.total === 0 && <EmptyState title="No customers found" />}
      {query.data && query.data.total > 0 && (
        <>
          <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
            {query.data.items.map((c) => (
              <li key={c.id} className="px-4 py-3">
                <p className="font-medium">{c.full_name}</p>
                <p className="text-sm text-slate-500">
                  {[c.email, c.phone].filter(Boolean).join(" · ")}
                </p>
                <NotesEditor key={c.notes ?? ""} businessId={business.id} customer={c} />
              </li>
            ))}
          </ul>
          <Pagination total={query.data.total} limit={LIMIT} offset={offset} onChange={setOffset} />
        </>
      )}
    </div>
  );
}
