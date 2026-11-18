import { useState } from "react";
import { Link, useParams } from "react-router";

import type { Employee } from "../../api/types";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { TextAreaField, TextField } from "../../components/ui/fields";
import { hasRole, useDashboard } from "./BusinessContext";
import { ExceptionsCard } from "./ExceptionsCard";
import { WeeklyScheduleEditor } from "./WeeklyScheduleEditor";
import { useEmployee, useServices, useSetEmployeeServices, useUpdateEmployee } from "./staffHooks";

function DetailsCard({ businessId, employee }: { businessId: string; employee: Employee }) {
  const update = useUpdateEmployee(businessId, employee.id);
  const [form, setForm] = useState({
    display_name: employee.display_name,
    email: employee.email ?? "",
    phone: employee.phone ?? "",
    bio: employee.bio ?? "",
  });
  return (
    <Card title="Details">
      <div className="grid gap-3 sm:grid-cols-2">
        <TextField
          label="Display name"
          name="display_name"
          value={form.display_name}
          onChange={(e) => setForm({ ...form, display_name: e.target.value })}
        />
        <TextField
          label="Email"
          name="email"
          value={form.email}
          onChange={(e) => setForm({ ...form, email: e.target.value })}
        />
        <TextField
          label="Phone"
          name="phone"
          value={form.phone}
          onChange={(e) => setForm({ ...form, phone: e.target.value })}
        />
        <div className="sm:col-span-2">
          <TextAreaField
            label="Bio (shown to customers)"
            name="bio"
            value={form.bio}
            onChange={(e) => setForm({ ...form, bio: e.target.value })}
          />
        </div>
      </div>
      {update.isError && <ErrorState error={update.error} />}
      {update.data?.active_future_appointments ? (
        <p className="mt-2 rounded-md bg-amber-50 p-2 text-sm text-amber-900">
          Deactivated. {update.data.active_future_appointments} upcoming appointment(s) are still
          assigned to this employee — reassign or cancel them under Appointments.
        </p>
      ) : null}
      <div className="mt-4 flex gap-2">
        <Button
          disabled={update.isPending}
          onClick={() =>
            update.mutate({
              display_name: form.display_name,
              email: form.email || null,
              phone: form.phone || null,
              bio: form.bio || null,
            })
          }
        >
          Save details
        </Button>
        <Button
          variant="secondary"
          disabled={update.isPending}
          onClick={() => update.mutate({ is_active: !employee.is_active })}
        >
          {employee.is_active ? "Deactivate" : "Reactivate"}
        </Button>
      </div>
    </Card>
  );
}

function ServicesCard({
  businessId,
  employee,
  editable,
}: {
  businessId: string;
  employee: Employee;
  editable: boolean;
}) {
  const services = useServices(businessId);
  const save = useSetEmployeeServices(businessId, employee.id);
  const [selected, setSelected] = useState(new Set(employee.service_ids));
  const toggle = (id: string) => {
    const next = new Set(selected);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelected(next);
  };
  return (
    <Card
      title="Services"
      actions={
        editable && (
          <Button disabled={save.isPending} onClick={() => save.mutate([...selected])}>
            Save
          </Button>
        )
      }
    >
      {services.isPending && <Spinner />}
      {services.data?.length === 0 && (
        <p className="text-sm text-slate-500">
          No services yet.{" "}
          <Link className="text-indigo-600" to="../../services" relative="path">
            Create one
          </Link>
          .
        </p>
      )}
      {save.isError && <ErrorState error={save.error} />}
      <div className="grid gap-2 sm:grid-cols-2">
        {services.data?.map((service) => (
          <label key={service.id} className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              disabled={!editable}
              checked={selected.has(service.id)}
              onChange={() => toggle(service.id)}
            />
            {service.name}
            {!service.is_active && <span className="text-xs text-slate-400">(inactive)</span>}
          </label>
        ))}
      </div>
    </Card>
  );
}

export function EmployeeDetailPage() {
  const { business, role } = useDashboard();
  const { user } = useAuth();
  const { employeeId = "" } = useParams();
  const employee = useEmployee(business.id, employeeId);

  if (employee.isPending) return <Spinner />;
  if (employee.isError) return <ErrorState error={employee.error} />;

  const isAdmin = hasRole(role, "ADMIN");
  const canEditSchedule = isAdmin || employee.data.user_id === user?.id;
  const common = {
    businessId: business.id,
    employeeId,
    editable: canEditSchedule,
    timezone: business.timezone,
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title={employee.data.display_name}
        subtitle={employee.data.is_active ? undefined : "Inactive — not bookable"}
      />
      {isAdmin && (
        <DetailsCard
          key={employee.data.id}
          businessId={business.id}
          employee={employee.data}
        />
      )}
      <ServicesCard
        key={employee.data.service_ids.join()}
        businessId={business.id}
        employee={employee.data}
        editable={isAdmin}
      />
      <WeeklyScheduleEditor {...common} kind="working-hours" title="Weekly working hours" />
      <WeeklyScheduleEditor {...common} kind="breaks" title="Weekly breaks" />
      <ExceptionsCard
        businessId={business.id}
        employeeId={employeeId}
        editable={canEditSchedule}
        title="Days off & custom hours"
      />
    </div>
  );
}
