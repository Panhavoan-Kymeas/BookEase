import type { AppointmentStatus } from "../../api/types";

const styles: Record<AppointmentStatus, string> = {
  PENDING: "bg-amber-100 text-amber-800",
  CONFIRMED: "bg-emerald-100 text-emerald-800",
  CANCELLED: "bg-slate-200 text-slate-600",
  COMPLETED: "bg-indigo-100 text-indigo-800",
  NO_SHOW: "bg-red-100 text-red-700",
};

export function StatusBadge({ status }: { status: AppointmentStatus }) {
  return <span className={`rounded px-2 py-0.5 text-xs ${styles[status]}`}>{status}</span>;
}
