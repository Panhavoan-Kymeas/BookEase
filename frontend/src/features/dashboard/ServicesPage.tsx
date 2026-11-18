import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import type { Service } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { EmptyState } from "../../components/ui/EmptyState";
import { ErrorState } from "../../components/ui/ErrorState";
import { FormError } from "../../components/ui/FormError";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { TextAreaField, TextField } from "../../components/ui/fields";
import { applyApiErrors } from "../../lib/forms";
import { formatMoney } from "../../lib/money";
import { hasRole, useDashboard } from "./BusinessContext";
import { useSaveService, useServices } from "./staffHooks";

const schema = z.object({
  name: z.string().trim().min(1, "Enter a name").max(200),
  description: z.string().trim().max(5000),
  duration_minutes: z.number({ error: "Enter minutes" }).int().min(5).max(1440),
  buffer_minutes: z.number({ error: "Enter minutes" }).int().min(0).max(240),
  price: z.string().regex(/^\d{1,8}(\.\d{1,2})?$/, "Enter a price like 15 or 15.50"),
  is_active: z.boolean(),
});
type Values = z.infer<typeof schema>;
const FIELDS = Object.keys(schema.shape);
const EMPTY: Values = {
  name: "",
  description: "",
  duration_minutes: 30,
  buffer_minutes: 0,
  price: "",
  is_active: true,
};

function ServiceForm({
  businessId,
  editing,
  onDone,
}: {
  businessId: string;
  editing: Service | null;
  onDone: () => void;
}) {
  const save = useSaveService(businessId);
  const [error, setError] = useState<string | null>(null);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: editing
      ? {
          name: editing.name,
          description: editing.description ?? "",
          duration_minutes: editing.duration_minutes,
          buffer_minutes: editing.buffer_minutes,
          price: editing.price,
          is_active: editing.is_active,
        }
      : EMPTY,
  });
  const { errors } = form.formState;
  const num = { valueAsNumber: true } as const;

  const onSubmit = form.handleSubmit((values) => {
    setError(null);
    save.mutate(
      { id: editing?.id, data: { ...values, description: values.description || null } },
      {
        onSuccess: () => {
          form.reset(EMPTY);
          onDone();
        },
        onError: (e) => setError(applyApiErrors(e, form.setError, FIELDS)),
      },
    );
  });

  return (
    <Card title={editing ? `Edit “${editing.name}”` : "New service"}>
      <form onSubmit={onSubmit} className="grid gap-3 sm:grid-cols-4" noValidate>
        <div className="sm:col-span-4">
          <FormError message={error} />
        </div>
        <div className="sm:col-span-2">
          <TextField label="Name" error={errors.name?.message} {...form.register("name")} />
        </div>
        <TextField
          label="Duration (min)"
          type="number"
          error={errors.duration_minutes?.message}
          {...form.register("duration_minutes", num)}
        />
        <TextField
          label="Buffer after (min)"
          type="number"
          error={errors.buffer_minutes?.message}
          {...form.register("buffer_minutes", num)}
        />
        <TextField
          label="Price"
          inputMode="decimal"
          error={errors.price?.message}
          {...form.register("price")}
        />
        <div className="sm:col-span-3">
          <TextAreaField
            label="Description"
            error={errors.description?.message}
            {...form.register("description")}
          />
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" {...form.register("is_active")} /> Bookable (active)
        </label>
        <div className="flex gap-2 sm:col-span-3 sm:justify-end">
          {editing && (
            <Button variant="secondary" onClick={onDone}>
              Cancel
            </Button>
          )}
          <Button type="submit" disabled={save.isPending}>
            {editing ? "Save" : "Create"}
          </Button>
        </div>
      </form>
    </Card>
  );
}

export function ServicesPage() {
  const { business, role } = useDashboard();
  const services = useServices(business.id);
  const [editing, setEditing] = useState<Service | null>(null);
  const isAdmin = hasRole(role, "ADMIN");

  return (
    <div className="space-y-6">
      <PageHeader title="Services" />
      {isAdmin && (
        <ServiceForm
          key={editing?.id ?? "new"}
          businessId={business.id}
          editing={editing}
          onDone={() => setEditing(null)}
        />
      )}
      {services.isPending && <Spinner />}
      {services.isError && (
        <ErrorState error={services.error} onRetry={() => void services.refetch()} />
      )}
      {services.data?.length === 0 && <EmptyState title="No services yet" />}
      {services.data && services.data.length > 0 && (
        <table className="w-full rounded-lg bg-white text-left text-sm shadow-sm">
          <thead className="text-slate-500">
            <tr>
              <th className="p-3">Name</th>
              <th>Duration</th>
              <th>Buffer</th>
              <th>Price</th>
              <th>Status</th>
              <th />
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {services.data.map((s) => (
              <tr key={s.id}>
                <td className="p-3 font-medium">{s.name}</td>
                <td>{s.duration_minutes} min</td>
                <td>{s.buffer_minutes} min</td>
                <td>{formatMoney(s.price, business.currency)}</td>
                <td>{s.is_active ? "Active" : <span className="text-slate-400">Inactive</span>}</td>
                <td className="pr-3 text-right">
                  {isAdmin && (
                    <button
                      type="button"
                      className="text-indigo-600 hover:underline"
                      onClick={() => setEditing(s)}
                    >
                      Edit
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
