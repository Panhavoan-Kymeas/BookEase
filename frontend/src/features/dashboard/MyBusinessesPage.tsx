import { Link } from "react-router";

import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { useMyBusinesses } from "./hooks";

const createLink = (
  <Link
    to="/dashboard/new"
    className="rounded-md bg-indigo-600 px-3 py-2 text-sm font-semibold text-white hover:bg-indigo-500"
  >
    New business
  </Link>
);

export function MyBusinessesPage() {
  const { data, isPending, isError, error, refetch } = useMyBusinesses();

  return (
    <div>
      <PageHeader title="Your businesses" actions={createLink} />
      {isPending && <Spinner />}
      {isError && <ErrorState error={error} onRetry={() => void refetch()} />}
      {data?.length === 0 && (
        <EmptyState
          title="You are not part of any business yet"
          description="Create a business to start taking bookings."
          action={createLink}
        />
      )}
      {data && data.length > 0 && (
        <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {data.map(({ business, role }) => (
            <li key={business.id}>
              <Link
                to={`/dashboard/${business.id}`}
                className="flex items-center justify-between px-4 py-3 hover:bg-slate-50"
              >
                <span>
                  <span className="font-medium">{business.name}</span>
                  <span className="ml-2 text-sm text-slate-500">{business.city}</span>
                </span>
                <span className="flex gap-2 text-xs">
                  {business.status === "INACTIVE" && (
                    <span className="rounded bg-slate-200 px-2 py-0.5">Inactive</span>
                  )}
                  <span className="rounded bg-indigo-50 px-2 py-0.5 text-indigo-700">{role}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
