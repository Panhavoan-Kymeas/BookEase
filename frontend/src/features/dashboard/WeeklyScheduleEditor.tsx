import { useState } from "react";

import type { WeeklyKind } from "../../api/staff";
import type { WeeklyInterval } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { Spinner } from "../../components/ui/Spinner";
import { useReplaceWeekly, useWeekly } from "./staffHooks";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

interface Row {
  weekday: number;
  start_time: string;
  end_time: string;
}

const toRows = (intervals: WeeklyInterval[]): Row[] =>
  intervals.map((i) => ({
    weekday: i.weekday,
    start_time: i.start_time.slice(0, 5),
    end_time: i.end_time.slice(0, 5),
  }));

interface Props {
  businessId: string;
  employeeId: string;
  kind: WeeklyKind;
  title: string;
  editable: boolean;
  timezone: string;
}

function Editor({ initial, ...props }: Props & { initial: Row[] }) {
  const save = useReplaceWeekly(props.businessId, props.employeeId, props.kind);
  const [rows, setRows] = useState<Row[]>(initial);
  const [saved, setSaved] = useState(false);

  const update = (index: number, patch: Partial<Row>) => {
    setSaved(false);
    setRows(rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
  };

  return (
    <Card
      title={props.title}
      actions={
        props.editable && (
          <Button
            disabled={save.isPending}
            onClick={() =>
              save.mutate(rows, {
                onSuccess: (r) => {
                  setRows(toRows(r));
                  setSaved(true);
                },
              })
            }
          >
            Save
          </Button>
        )
      }
    >
      <p className="mb-3 text-xs text-slate-500">
        Times are in the business timezone ({props.timezone}).
      </p>
      {save.isError && <ErrorState error={save.error} />}
      {saved && <p className="mb-2 text-sm text-emerald-700">Saved.</p>}
      <div className="space-y-2">
        {DAYS.map((day, dayIndex) => {
          const weekday = dayIndex + 1;
          const dayRows = rows
            .map((row, index) => ({ row, index }))
            .filter((r) => r.row.weekday === weekday);
          return (
            <div key={day} className="grid grid-cols-[6rem_1fr] items-start gap-2 text-sm">
              <span className="pt-1.5 text-slate-600">{day}</span>
              <div className="space-y-1">
                {dayRows.length === 0 && <span className="block pt-1.5 text-slate-400">—</span>}
                {dayRows.map(({ row, index }) => (
                  <div key={index} className="flex items-center gap-2">
                    <input
                      type="time"
                      aria-label={`${day} start`}
                      value={row.start_time}
                      disabled={!props.editable}
                      onChange={(e) => update(index, { start_time: e.target.value })}
                      className="rounded px-2 py-1 ring-1 ring-slate-300"
                    />
                    <span>–</span>
                    <input
                      type="time"
                      aria-label={`${day} end`}
                      value={row.end_time}
                      disabled={!props.editable}
                      onChange={(e) => update(index, { end_time: e.target.value })}
                      className="rounded px-2 py-1 ring-1 ring-slate-300"
                    />
                    {props.editable && (
                      <button
                        type="button"
                        className="text-xs text-red-600 hover:underline"
                        onClick={() => {
                          setSaved(false);
                          setRows(rows.filter((_, i) => i !== index));
                        }}
                      >
                        remove
                      </button>
                    )}
                  </div>
                ))}
                {props.editable && (
                  <button
                    type="button"
                    className="text-xs text-indigo-600 hover:underline"
                    onClick={() => {
                      setSaved(false);
                      setRows([...rows, { weekday, start_time: "09:00", end_time: "17:00" }]);
                    }}
                  >
                    + add interval
                  </button>
                )}
              </div>
            </div>
          );
        })}
      </div>
    </Card>
  );
}

export function WeeklyScheduleEditor(props: Props) {
  const query = useWeekly(props.businessId, props.employeeId, props.kind);
  if (query.isPending) return <Spinner />;
  if (query.isError) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return <Editor {...props} initial={toRows(query.data)} />;
}
