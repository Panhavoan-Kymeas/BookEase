import { type FormEvent, useState } from "react";
import { Link, useSearchParams } from "react-router";

import { Button } from "../../components/ui/Button";
import { EmptyState } from "../../components/ui/EmptyState";
import { Initials } from "../../components/ui/Initials";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Pagination } from "../../components/ui/Pagination";
import { Spinner } from "../../components/ui/Spinner";
import { usePublicBusinesses } from "./hooks";

const PAGE_SIZE = 12;

export function DiscoverPage() {
  const [params, setParams] = useSearchParams();
  const q = params.get("q") ?? "";
  const city = params.get("city") ?? "";
  const offset = Number(params.get("offset") ?? 0) || 0;
  const [draft, setDraft] = useState({ q, city });
  const { data, isPending, isError, error, refetch, isFetching } = usePublicBusinesses({
    q,
    city,
    limit: PAGE_SIZE,
    offset,
  });

  const search = (event: FormEvent) => {
    event.preventDefault();
    setParams({ ...(draft.q && { q: draft.q }), ...(draft.city && { city: draft.city }) });
  };

  return (
    <div>
      <PageHeader title="Find a business" subtitle="Salons, clinics, trainers, tutors and more." />
      <form onSubmit={search} className="mb-6 flex flex-wrap gap-2" role="search">
        <input
          aria-label="Search by name"
          placeholder="Search by name"
          value={draft.q}
          onChange={(e) => setDraft({ ...draft, q: e.target.value })}
          className="min-w-48 flex-1 rounded-md px-3 py-2 text-sm ring-1 ring-slate-300"
        />
        <input
          aria-label="City"
          placeholder="City"
          value={draft.city}
          onChange={(e) => setDraft({ ...draft, city: e.target.value })}
          className="w-40 rounded-md px-3 py-2 text-sm ring-1 ring-slate-300"
        />
        <Button type="submit">Search</Button>
      </form>

      {isPending && <Spinner />}
      {isError && <ErrorState error={error} onRetry={() => void refetch()} />}
      {data && data.items.length === 0 && (
        <EmptyState title="No businesses found" description="Try a different name or city." />
      )}
      {data && data.items.length > 0 && (
        <>
          <ul
            className={`grid gap-4 sm:grid-cols-2 lg:grid-cols-3 ${isFetching ? "opacity-60" : ""}`}
          >
            {data.items.map((business) => (
              <li key={business.id}>
                <Link
                  to={`/b/${business.id}`}
                  className="flex h-full gap-3 rounded-lg border border-slate-200 bg-white p-4 shadow-sm transition-colors hover:border-indigo-300"
                >
                  <Initials name={business.name} />
                  <div className="min-w-0">
                    <p className="font-semibold text-slate-900">{business.name}</p>
                    <p className="text-sm text-slate-500">
                      {[business.city, business.country].filter(Boolean).join(", ") || "—"}
                    </p>
                    {business.description && (
                      <p className="mt-2 line-clamp-2 text-sm text-slate-600">
                        {business.description}
                      </p>
                    )}
                    <p className="mt-3 text-sm font-medium text-indigo-600">View &amp; book →</p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
          <Pagination
            total={data.total}
            limit={PAGE_SIZE}
            offset={offset}
            onChange={(next) => setParams({ ...Object.fromEntries(params), offset: String(next) })}
          />
        </>
      )}
    </div>
  );
}
