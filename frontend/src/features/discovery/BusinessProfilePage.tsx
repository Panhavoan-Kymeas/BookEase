import { Link, useParams } from "react-router";

import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { usePublicBusiness } from "./hooks";

export function BusinessProfilePage() {
  const { businessId = "" } = useParams();
  const { data: business, isPending, isError, error, refetch } = usePublicBusiness(businessId);

  if (isPending) return <Spinner />;
  if (isError) return <ErrorState error={error} onRetry={() => void refetch()} />;

  const address = [
    business.address_line1,
    business.address_line2,
    business.postal_code,
    business.city,
    business.region,
    business.country,
  ]
    .filter(Boolean)
    .join(", ");

  return (
    <div className="space-y-6">
      <PageHeader
        title={business.name}
        subtitle={address || undefined}
        actions={
          <Link
            to="book"
            className="rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-500"
          >
            Book an appointment
          </Link>
        }
      />
      {business.description && <p className="max-w-2xl text-slate-700">{business.description}</p>}
      <dl className="grid max-w-xl grid-cols-[auto_1fr] gap-x-6 gap-y-2 text-sm">
        {business.phone && (
          <>
            <dt className="text-slate-500">Phone</dt>
            <dd>{business.phone}</dd>
          </>
        )}
        {business.email && (
          <>
            <dt className="text-slate-500">Email</dt>
            <dd>{business.email}</dd>
          </>
        )}
        {business.website && (
          <>
            <dt className="text-slate-500">Website</dt>
            <dd>
              <a
                className="text-indigo-600 hover:underline"
                href={business.website}
                target="_blank"
                rel="noreferrer noopener"
              >
                {business.website}
              </a>
            </dd>
          </>
        )}
        <dt className="text-slate-500">Timezone</dt>
        <dd>{business.timezone}</dd>
      </dl>
    </div>
  );
}
