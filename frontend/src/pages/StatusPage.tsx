import { PageHeader } from "../components/ui/PageHeader";
import { SystemStatus } from "../features/system/SystemStatus";

export function StatusPage() {
  return (
    <div className="max-w-sm">
      <PageHeader title="System status" />
      <SystemStatus />
    </div>
  );
}
