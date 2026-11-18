import { SystemStatus } from "../features/system/SystemStatus";

export function HomePage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-3xl font-bold tracking-tight">BookEase</h1>
        <p className="mt-2 text-slate-600">Appointment booking for service businesses.</p>
        <p className="mt-1 text-sm text-slate-500">
          Under active development — business discovery and booking arrive in upcoming phases.
        </p>
      </div>
      <div className="max-w-sm">
        <SystemStatus />
      </div>
    </div>
  );
}
