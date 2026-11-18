import { Spinner } from "../../components/ui/Spinner";
import { ErrorState } from "../../components/ui/ErrorState";
import { useReadiness } from "./useReadiness";

const labels: Record<string, string> = { database: "PostgreSQL", redis: "Redis" };

export function SystemStatus() {
  const { data, isPending, isError, error, refetch } = useReadiness();

  return (
    <section className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-sm font-semibold text-slate-700">System status</h2>
      <div className="mt-3">
        {isPending && <Spinner label="Checking services…" />}
        {isError && <ErrorState error={error} onRetry={() => void refetch()} />}
        {data && (
          <ul className="space-y-1 text-sm">
            {Object.entries(data.checks).map(([name, status]) => (
              <li key={name} className="flex items-center gap-2">
                <span
                  className={`h-2 w-2 rounded-full ${status === "ok" ? "bg-emerald-500" : "bg-red-500"}`}
                />
                <span>{labels[name] ?? name}</span>
                <span className="text-slate-500">
                  {status === "ok" ? "operational" : "unavailable"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
