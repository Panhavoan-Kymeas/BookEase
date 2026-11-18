import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { FormError } from "../../components/ui/FormError";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { TextField } from "../../components/ui/fields";
import { applyApiErrors } from "../../lib/forms";
import { hasRole, useDashboard } from "./BusinessContext";
import { useCreateEmployee, useEmployees, useServices } from "./staffHooks";

const schema = z.object({
  display_name: z.string().trim().min(1, "Enter a name").max(200),
  email: z.union([z.literal(""), z.email("Enter a valid email")]),
});

function AddEmployeeForm({ businessId }: { businessId: string }) {
  const create = useCreateEmployee(businessId);
  const [error, setError] = useState<string | null>(null);
  const form = useForm<z.infer<typeof schema>>({
    resolver: zodResolver(schema),
    defaultValues: { display_name: "", email: "" },
  });
  const onSubmit = form.handleSubmit((values) => {
    setError(null);
    create.mutate(
      { display_name: values.display_name, email: values.email || null },
      {
        onSuccess: () => form.reset(),
        onError: (e) => setError(applyApiErrors(e, form.setError, ["display_name", "email"])),
      },
    );
  });
  return (
    <Card title="Add employee">
      <form
        onSubmit={onSubmit}
        className="grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
        noValidate
      >
        <div className="sm:col-span-3">
          <FormError message={error} />
        </div>
        <TextField
          label="Display name"
          error={form.formState.errors.display_name?.message}
          {...form.register("display_name")}
        />
        <TextField
          label="Email (optional)"
          type="email"
          error={form.formState.errors.email?.message}
          {...form.register("email")}
        />
        <Button type="submit" disabled={create.isPending}>
          Add
        </Button>
      </form>
      <p className="mt-2 text-xs text-slate-500">
        Employees don't need an account to be bookable. Invite them from Members to let them log in.
      </p>
    </Card>
  );
}

export function EmployeesPage() {
  const { business, role } = useDashboard();
  const employees = useEmployees(business.id);
  const services = useServices(business.id);
  const serviceName = new Map(services.data?.map((s) => [s.id, s.name]));

  return (
    <div className="space-y-6">
      <PageHeader title="Employees" />
      {hasRole(role, "ADMIN") && <AddEmployeeForm businessId={business.id} />}
      {employees.isPending && <Spinner />}
      {employees.isError && (
        <ErrorState error={employees.error} onRetry={() => void employees.refetch()} />
      )}
      {employees.data?.length === 0 && (
        <EmptyState title="No employees yet" description="Add the people customers can book." />
      )}
      {employees.data && employees.data.length > 0 && (
        <ul className="divide-y divide-slate-200 rounded-lg border border-slate-200 bg-white">
          {employees.data.map((employee) => (
            <li key={employee.id}>
              <Link to={employee.id} className="block px-4 py-3 hover:bg-slate-50">
                <div className="flex items-center justify-between">
                  <span className="font-medium">{employee.display_name}</span>
                  <span className="flex gap-2 text-xs">
                    {employee.user_id && (
                      <span className="rounded bg-slate-100 px-2 py-0.5">has account</span>
                    )}
                    {!employee.is_active && (
                      <span className="rounded bg-slate-200 px-2 py-0.5">Inactive</span>
                    )}
                  </span>
                </div>
                <p className="mt-1 text-sm text-slate-500">
                  {employee.service_ids
                    .map((id) => serviceName.get(id))
                    .filter(Boolean)
                    .join(", ") || "No services assigned"}
                </p>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
