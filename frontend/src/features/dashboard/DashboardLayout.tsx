import { NavLink, Outlet, useParams } from "react-router";

import type { MemberRole } from "../../api/types";
import { ErrorState } from "../../components/ui/ErrorState";
import { Spinner } from "../../components/ui/Spinner";
import { type DashboardContext, hasRole } from "./BusinessContext";
import { useBusiness, useMyBusinesses } from "./hooks";

interface NavItem {
  to: string;
  label: string;
  minimum: MemberRole;
}

const NAV: NavItem[] = [
  { to: "", label: "Overview", minimum: "STAFF" },
  { to: "calendar", label: "Calendar", minimum: "STAFF" },
  { to: "appointments", label: "Appointments", minimum: "STAFF" },
  { to: "customers", label: "Customers", minimum: "STAFF" },
  { to: "employees", label: "Employees & schedules", minimum: "STAFF" },
  { to: "services", label: "Services", minimum: "STAFF" },
  { to: "holidays", label: "Holidays", minimum: "STAFF" },
  { to: "payments", label: "Payments", minimum: "ADMIN" },
  { to: "members", label: "Members", minimum: "ADMIN" },
  { to: "settings", label: "Settings", minimum: "ADMIN" },
];

export function DashboardLayout() {
  const { businessId = "" } = useParams();
  const business = useBusiness(businessId);
  const memberships = useMyBusinesses();

  if (business.isPending || memberships.isPending) return <Spinner />;
  if (business.isError) return <ErrorState error={business.error} />;
  if (memberships.isError) return <ErrorState error={memberships.error} />;

  const role = memberships.data.find((m) => m.business.id === businessId)?.role;
  if (!role) return <ErrorState error={new Error("You are not a member of this business.")} />;

  const context: DashboardContext = { business: business.data, role };

  return (
    <div className="grid gap-6 md:grid-cols-[12rem_1fr]">
      <aside>
        <p className="truncate font-semibold">{business.data.name}</p>
        <p className="mb-4 text-xs text-slate-500">{role}</p>
        <nav className="flex gap-1 overflow-x-auto md:flex-col">
          {NAV.filter((item) => hasRole(role, item.minimum)).map((item) => (
            <NavLink
              key={item.label}
              to={item.to}
              end
              className={({ isActive }) =>
                `rounded-md px-3 py-2 text-sm ${isActive ? "bg-indigo-50 font-medium text-indigo-700" : "text-slate-700 hover:bg-slate-100"}`
              }
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <div className="min-w-0">
        <Outlet context={context} />
      </div>
    </div>
  );
}
