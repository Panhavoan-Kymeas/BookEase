import { useState } from "react";

import type { ExceptionKind } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { Spinner } from "../../components/ui/Spinner";
import { useCreateException, useDeleteException, useExceptions } from "./staffHooks";
import { TextButton } from "../../components/ui/TextButton";

interface Props {
  businessId: string;
  /** Omit for business-wide closures (holidays). */
  employeeId?: string;
  editable: boolean;
  title: string;
}

const today = () => new Date().toISOString().slice(0, 10);

export function ExceptionsCard({ businessId, employeeId, editable, title }: Props) {
  const list = useExceptions(businessId, {
    employee_id: employeeId,
    date_from: today(),
    limit: 100,
  });
  const create = useCreateException(businessId);
  const remove = useDeleteException(businessId);
  const [form, setForm] = useState({
    kind: "UNAVAILABLE" as ExceptionKind,
    start_date: today(),
    end_date: today(),
    start_time: "",
    end_time: "",
    reason: "",
  });

  const submit = () =>
    create.mutate(
      {
        employee_id: employeeId ?? null,
        kind: form.kind,
        start_date: form.start_date,
        end_date: form.end_date,
        start_time: form.start_time || null,
        end_time: form.end_time || null,
        reason: form.reason || null,
      },
      { onSuccess: () => setForm({ ...form, start_time: "", end_time: "", reason: "" }) },
    );

  const input = "rounded px-2 py-1 text-sm ring-1 ring-slate-300";
  const items = list.data?.items.filter((e) => (employeeId ? true : e.employee_id === null));

  return (
    <Card title={title}>
      {list.isPending && <Spinner />}
      {list.isError && <ErrorState error={list.error} />}
      {items && items.length === 0 && <p className="text-sm text-slate-500">Nothing scheduled.</p>}
      {items && items.length > 0 && (
        <ul className="mb-4 divide-y divide-slate-100 text-sm">
          {items.map((e) => (
            <li key={e.id} className="flex items-center justify-between py-2">
              <span>
                <span className="font-medium">
                  {e.start_date}
                  {e.end_date !== e.start_date && ` → ${e.end_date}`}
                </span>
                {" · "}
                {e.kind === "CUSTOM_HOURS"
                  ? `Custom hours ${e.start_time?.slice(0, 5)}–${e.end_time?.slice(0, 5)}`
                  : e.start_time
                    ? `Unavailable ${e.start_time.slice(0, 5)}–${e.end_time?.slice(0, 5)}`
                    : "Closed all day"}
                {e.employee_id === null && employeeId && " (business-wide)"}
                {e.reason && <span className="text-slate-500"> · {e.reason}</span>}
              </span>
              {editable && (employeeId ? e.employee_id !== null : true) && (
                <TextButton
                  tone="danger"
                  disabled={remove.isPending}
                  onClick={() => remove.mutate(e.id)}
                >
                  Remove
                </TextButton>
              )}
            </li>
          ))}
        </ul>
      )}
      {editable && (
        <div className="flex flex-wrap items-end gap-2 border-t border-slate-100 pt-3">
          {employeeId && (
            <select
              aria-label="Type"
              value={form.kind}
              className={input}
              onChange={(e) => setForm({ ...form, kind: e.target.value as ExceptionKind })}
            >
              <option value="UNAVAILABLE">Unavailable</option>
              <option value="CUSTOM_HOURS">Custom hours</option>
            </select>
          )}
          <input
            type="date"
            aria-label="From"
            value={form.start_date}
            className={input}
            onChange={(e) => setForm({ ...form, start_date: e.target.value })}
          />
          <input
            type="date"
            aria-label="To"
            value={form.end_date}
            className={input}
            onChange={(e) => setForm({ ...form, end_date: e.target.value })}
          />
          <input
            type="time"
            aria-label="Start time (optional)"
            value={form.start_time}
            className={input}
            onChange={(e) => setForm({ ...form, start_time: e.target.value })}
          />
          <input
            type="time"
            aria-label="End time (optional)"
            value={form.end_time}
            className={input}
            onChange={(e) => setForm({ ...form, end_time: e.target.value })}
          />
          <input
            aria-label="Reason"
            placeholder="Reason"
            value={form.reason}
            className={input}
            onChange={(e) => setForm({ ...form, reason: e.target.value })}
          />
          <Button onClick={submit} disabled={create.isPending}>
            Add
          </Button>
          {create.isError && (
            <div className="w-full">
              <ErrorState error={create.error} />
            </div>
          )}
          <p className="w-full text-xs text-slate-500">
            Leave times empty for a full day. Custom hours replace the weekly hours on those dates.
          </p>
        </div>
      )}
    </Card>
  );
}
