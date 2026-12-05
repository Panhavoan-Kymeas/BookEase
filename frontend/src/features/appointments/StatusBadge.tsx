import type { AppointmentStatus } from "../../api/types";

const STYLES: Record<AppointmentStatus, [label: string, classes: string]> = {
  PENDING: ["Pending", "bg-amber-50 text-amber-800 ring-amber-200"],
  CONFIRMED: ["Confirmed", "bg-emerald-50 text-emerald-800 ring-emerald-200"],
  CANCELLED: ["Cancelled", "bg-slate-100 text-slate-600 ring-slate-200"],
  COMPLETED: ["Completed", "bg-indigo-50 text-indigo-800 ring-indigo-200"],
  NO_SHOW: ["No-show", "bg-red-50 text-red-700 ring-red-200"],
};

export function StatusBadge({ status }: { status: AppointmentStatus }) {
  const [label, classes] = STYLES[status];
  return (
    <span
      className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset ${classes}`}
    >
      {label}
    </span>
  );
}
