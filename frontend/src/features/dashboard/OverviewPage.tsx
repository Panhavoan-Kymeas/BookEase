import { Card } from "../../components/ui/Card";
import { PageHeader } from "../../components/ui/PageHeader";
import { useDashboard } from "./BusinessContext";

export function OverviewPage() {
  const { business } = useDashboard();
  return (
    <div className="space-y-6">
      <PageHeader title="Overview" subtitle={`${business.name} · ${business.timezone}`} />
      <Card title="Booking settings">
        <dl className="grid grid-cols-2 gap-y-2 text-sm sm:grid-cols-4">
          <dt className="text-slate-500">Status</dt>
          <dd>{business.status}</dd>
          <dt className="text-slate-500">Slot interval</dt>
          <dd>{business.slot_interval_minutes} min</dd>
          <dt className="text-slate-500">Minimum notice</dt>
          <dd>{business.booking_min_notice_minutes} min</dd>
          <dt className="text-slate-500">Book ahead</dt>
          <dd>{business.booking_max_advance_days} days</dd>
          <dt className="text-slate-500">Cancellation notice</dt>
          <dd>{business.cancellation_notice_minutes} min</dd>
          <dt className="text-slate-500">Auto-confirm</dt>
          <dd>{business.auto_confirm_bookings ? "Yes" : "No"}</dd>
        </dl>
      </Card>
    </div>
  );
}
