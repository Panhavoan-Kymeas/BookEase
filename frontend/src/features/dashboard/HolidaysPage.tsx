import { PageHeader } from "../../components/ui/PageHeader";
import { hasRole, useDashboard } from "./BusinessContext";
import { ExceptionsCard } from "./ExceptionsCard";

export function HolidaysPage() {
  const { business, role } = useDashboard();
  return (
    <div className="space-y-6">
      <PageHeader
        title="Holidays & closures"
        subtitle="Business-wide closures apply to every employee."
      />
      <ExceptionsCard
        businessId={business.id}
        editable={hasRole(role, "ADMIN")}
        title="Upcoming closures"
      />
    </div>
  );
}
