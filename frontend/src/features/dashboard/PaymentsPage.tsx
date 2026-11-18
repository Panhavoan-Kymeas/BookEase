import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { paymentsApi } from "../../api/payments";
import type { Payment, PaymentStatus } from "../../api/types";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Pagination } from "../../components/ui/Pagination";
import { Spinner } from "../../components/ui/Spinner";
import { formatMoney } from "../../lib/money";
import { formatDateTime } from "../../lib/time";
import { useDashboard } from "./BusinessContext";

const LIMIT = 25;
const STATUS_STYLE: Record<PaymentStatus, string> = {
  SUCCEEDED: "bg-emerald-100 text-emerald-800",
  FAILED: "bg-red-100 text-red-700",
  REFUNDED: "bg-slate-200 text-slate-700",
};

function RefundButton({ payment }: { payment: Payment }) {
  const { business } = useDashboard();
  const queryClient = useQueryClient();
  const refund = useMutation({
    mutationFn: () => paymentsApi.refund(business.id, payment.id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["business-payments", business.id] });
      void queryClient.invalidateQueries({ queryKey: ["business-appointments"] });
    },
  });
  if (payment.status !== "SUCCEEDED") return null;
  return (
    <>
      <button
        type="button"
        className="text-xs text-red-600 hover:underline disabled:opacity-50"
        disabled={refund.isPending}
        onClick={() => window.confirm("Refund this payment (simulated)?") && refund.mutate()}
      >
        refund
      </button>
      {refund.isError && <span className="ml-2 text-xs text-red-600">{refund.error.message}</span>}
    </>
  );
}

export function PaymentsPage() {
  const { business } = useDashboard();
  const [status, setStatus] = useState<PaymentStatus | "">("");
  const [offset, setOffset] = useState(0);
  const filters = { status: status || undefined, limit: LIMIT, offset };
  const query = useQuery({
    queryKey: ["business-payments", business.id, filters],
    queryFn: () => paymentsApi.forBusiness(business.id, filters),
  });
  return (
    <div className="space-y-6">
      <PageHeader
        title="Payments"
        subtitle="Simulated card payments — no real money moves. Cancelling a paid appointment refunds it automatically."
      />
      <select
        aria-label="Status"
        className="rounded-md px-2 py-1.5 text-sm ring-1 ring-slate-300"
        value={status}
        onChange={(e) => {
          setStatus(e.target.value as PaymentStatus | "");
          setOffset(0);
        }}
      >
        <option value="">Any status</option>
        <option value="SUCCEEDED">Succeeded</option>
        <option value="FAILED">Failed</option>
        <option value="REFUNDED">Refunded</option>
      </select>
      {query.isPending && <Spinner />}
      {query.isError && <ErrorState error={query.error} onRetry={() => void query.refetch()} />}
      {query.data?.total === 0 && <EmptyState title="No payments yet" />}
      {query.data && query.data.total > 0 && (
        <>
          <table className="w-full rounded-lg bg-white text-left text-sm shadow-sm">
            <thead className="text-slate-500">
              <tr>
                <th className="p-3">When</th>
                <th>Amount</th>
                <th>Status</th>
                <th>Reference</th>
                <th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {query.data.items.map((p) => (
                <tr key={p.id}>
                  <td className="p-3">{formatDateTime(p.created_at, business.timezone)}</td>
                  <td>{formatMoney(p.amount, p.currency)}</td>
                  <td>
                    <span className={`rounded px-2 py-0.5 text-xs ${STATUS_STYLE[p.status]}`}>
                      {p.status}
                    </span>
                    {p.failure_reason && (
                      <span className="ml-1 text-xs text-slate-500">{p.failure_reason}</span>
                    )}
                    {p.refunded_at && (
                      <span className="ml-1 text-xs text-slate-500">
                        {formatDateTime(p.refunded_at, business.timezone)}
                      </span>
                    )}
                  </td>
                  <td className="font-mono text-xs text-slate-500">{p.provider_reference}</td>
                  <td className="pr-3">
                    <RefundButton payment={p} />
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
