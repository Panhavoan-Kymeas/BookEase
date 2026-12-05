import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router";

import { employeesApi, servicesApi } from "../../api/staff";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { Initials } from "../../components/ui/Initials";
import { Spinner } from "../../components/ui/Spinner";
import { formatMoney } from "../../lib/money";
import { usePublicBusiness } from "./hooks";

const primaryLink =
  "rounded-md bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-sm hover:bg-indigo-500";

export function BusinessProfilePage() {
  const { businessId = "" } = useParams();
  const { data: business, isPending, isError, error, refetch } = usePublicBusiness(businessId);
  const services = useQuery({
    queryKey: ["public-services", businessId],
    queryFn: () => servicesApi.listPublic(businessId),
  });
  const team = useQuery({
    queryKey: ["public-employees", businessId, ""],
    queryFn: () => employeesApi.listPublic(businessId),
  });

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
      <section className="flex flex-wrap items-start gap-4 rounded-lg border border-slate-200 bg-white p-6 shadow-sm">
        <Initials name={business.name} size="lg" />
        <div className="min-w-0 flex-1">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">{business.name}</h1>
          {address && <p className="mt-1 text-sm text-slate-600">{address}</p>}
          {business.description && (
            <p className="mt-3 max-w-2xl text-slate-700">{business.description}</p>
          )}
          <p className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-sm text-slate-500">
            {business.phone && (
              <span>
                Phone: <span className="text-slate-700">{business.phone}</span>
              </span>
            )}
            {business.email && (
              <span>
                Email: <span className="text-slate-700">{business.email}</span>
              </span>
            )}
            {business.website && (
              <a
                className="text-indigo-600 hover:underline"
                href={business.website}
                target="_blank"
                rel="noreferrer noopener"
              >
                Website
              </a>
            )}
            <span>Times shown in {business.timezone}</span>
          </p>
        </div>
        <Link to="book" className={primaryLink}>
          Book an appointment
        </Link>
      </section>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2">
          <Card title="Services">
            {services.isPending && <Spinner />}
            {services.isError && <ErrorState error={services.error} />}
            {services.data?.length === 0 && (
              <EmptyState title="No services yet" description="Check back later." />
            )}
            <ul className="divide-y divide-slate-100">
              {services.data?.map((service) => (
                <li key={service.id} className="flex items-center gap-4 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium text-slate-900">{service.name}</p>
                    {service.description && (
                      <p className="text-sm text-slate-500">{service.description}</p>
                    )}
                    <p className="mt-0.5 text-sm text-slate-600">
                      {service.duration_minutes} min ·{" "}
                      {formatMoney(service.price, business.currency)}
                    </p>
                  </div>
                  <Link
                    to={`book?service=${service.id}`}
                    className="rounded-md px-3 py-1.5 text-sm font-semibold text-indigo-700 ring-1 ring-indigo-200 hover:bg-indigo-50"
                  >
                    Book
                  </Link>
                </li>
              ))}
            </ul>
          </Card>
        </div>
        <Card title="Team">
          {team.isPending && <Spinner />}
          {team.isError && <ErrorState error={team.error} />}
          <ul className="space-y-3">
            {team.data?.map((employee) => (
              <li key={employee.id} className="flex items-start gap-3">
                <Initials name={employee.display_name} size="sm" />
                <div>
                  <p className="text-sm font-medium text-slate-900">{employee.display_name}</p>
                  {employee.bio && <p className="text-sm text-slate-500">{employee.bio}</p>}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </div>
  );
}
