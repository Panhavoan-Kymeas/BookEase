import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { paymentsApi, TEST_CARDS } from "../../api/payments";
import type { Appointment } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { ErrorState } from "../../components/ui/ErrorState";
import { formatMoney } from "../../lib/money";

/** Simulated card payment: the test card decides the outcome; no real money moves. */
export function PayPanel({
  appointment,
  onDone,
}: {
  appointment: Appointment;
  onDone: () => void;
}) {
  const queryClient = useQueryClient();
  const [token, setToken] = useState<string>(TEST_CARDS[0].token);
  // Same key for repeated clicks with the same card; a declined attempt doesn't consume it.
  const idempotencyKey = useMemo(() => crypto.randomUUID(), [token]); // eslint-disable-line react-hooks/exhaustive-deps
  const pay = useMutation({
    mutationFn: () => paymentsApi.pay(appointment.id, token, idempotencyKey),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["my-appointments"] });
      onDone();
    },
  });
  return (
    <div className="space-y-3 rounded-md bg-slate-50 p-3">
      <p className="text-sm">
        Pay <strong>{formatMoney(appointment.price, appointment.currency)}</strong>{" "}
        <span className="rounded bg-amber-100 px-1.5 py-0.5 text-xs text-amber-800">
          simulated — no real charge
        </span>
      </p>
      <select
        aria-label="Test card"
        value={token}
        onChange={(e) => setToken(e.target.value)}
        className="w-full rounded-md px-3 py-2 text-sm ring-1 ring-slate-300"
      >
        {TEST_CARDS.map((c) => (
          <option key={c.token} value={c.token}>
            {c.label}
          </option>
        ))}
      </select>
      {pay.isError && <ErrorState error={pay.error} />}
      <Button disabled={pay.isPending} onClick={() => pay.mutate()}>
        {pay.isPending ? "Paying…" : "Pay now"}
      </Button>
    </div>
  );
}
