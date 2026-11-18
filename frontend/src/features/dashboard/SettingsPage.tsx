import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import type { Business, BusinessUpdate } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { FormError } from "../../components/ui/FormError";
import { PageHeader } from "../../components/ui/PageHeader";
import { SelectField, TextField } from "../../components/ui/fields";
import { applyApiErrors, emptyToNull } from "../../lib/forms";
import { BusinessProfileFields } from "./BusinessProfileFields";
import { useDashboard } from "./BusinessContext";
import { PROFILE_FIELDS, profileSchema } from "./businessForm";
import { useUpdateBusiness } from "./hooks";

const SLOT_INTERVALS = [5, 10, 15, 20, 30, 60] as const;

const schema = profileSchema.extend({
  status: z.enum(["ACTIVE", "INACTIVE"]),
  booking_min_notice_minutes: z.number().int().min(0).max(43200),
  booking_max_advance_days: z.number().int().min(1).max(365),
  slot_interval_minutes: z
    .number()
    .refine((v) => SLOT_INTERVALS.includes(v as 5), "Invalid interval"),
  cancellation_notice_minutes: z.number().int().min(0).max(43200),
  auto_confirm_bookings: z.boolean(),
});
type Values = z.infer<typeof schema>;
const FIELDS = [
  ...PROFILE_FIELDS,
  "status",
  "booking_min_notice_minutes",
  "booking_max_advance_days",
  "slot_interval_minutes",
  "cancellation_notice_minutes",
];

function toValues(b: Business): Values {
  const text = (value: string | null) => value ?? "";
  return {
    name: b.name,
    description: text(b.description),
    timezone: b.timezone,
    currency: b.currency,
    address_line1: text(b.address_line1),
    address_line2: text(b.address_line2),
    city: text(b.city),
    region: text(b.region),
    postal_code: text(b.postal_code),
    country: text(b.country),
    phone: text(b.phone),
    email: text(b.email),
    website: text(b.website),
    status: b.status,
    booking_min_notice_minutes: b.booking_min_notice_minutes,
    booking_max_advance_days: b.booking_max_advance_days,
    slot_interval_minutes: b.slot_interval_minutes,
    cancellation_notice_minutes: b.cancellation_notice_minutes,
    auto_confirm_bookings: b.auto_confirm_bookings,
  };
}

export function SettingsPage() {
  const { business } = useDashboard();
  const update = useUpdateBusiness(business.id);
  const [message, setMessage] = useState<{ error: boolean; text: string } | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors, isDirty },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: toValues(business) });

  const onSubmit = handleSubmit((values) => {
    setMessage(null);
    update.mutate(emptyToNull(values) as BusinessUpdate, {
      onSuccess: (saved) => {
        reset(toValues(saved));
        setMessage({ error: false, text: "Settings saved." });
      },
      onError: (error) =>
        setMessage({ error: true, text: applyApiErrors(error, setError, FIELDS) }),
    });
  });

  const num = { valueAsNumber: true } as const;

  return (
    <div className="space-y-6">
      <PageHeader title="Settings" />
      <form onSubmit={onSubmit} className="space-y-6" noValidate>
        {message?.error ? (
          <FormError message={message.text} />
        ) : (
          message && <p className="text-sm text-emerald-700">{message.text}</p>
        )}
        <Card title="Profile">
          <BusinessProfileFields register={register} errors={errors} />
        </Card>
        <Card title="Booking rules">
          <div className="grid gap-4 sm:grid-cols-2">
            <SelectField
              label="Status"
              error={errors.status?.message}
              {...register("status")}
              hint="Inactive businesses are hidden from customers."
            >
              <option value="ACTIVE">Active</option>
              <option value="INACTIVE">Inactive</option>
            </SelectField>
            <SelectField
              label="Slot interval"
              error={errors.slot_interval_minutes?.message}
              {...register("slot_interval_minutes", num)}
            >
              {SLOT_INTERVALS.map((v) => (
                <option key={v} value={v}>
                  {v} minutes
                </option>
              ))}
            </SelectField>
            <TextField
              label="Minimum notice (minutes)"
              type="number"
              min={0}
              error={errors.booking_min_notice_minutes?.message}
              {...register("booking_min_notice_minutes", num)}
            />
            <TextField
              label="Book up to (days ahead)"
              type="number"
              min={1}
              max={365}
              error={errors.booking_max_advance_days?.message}
              {...register("booking_max_advance_days", num)}
            />
            <TextField
              label="Cancellation notice (minutes)"
              type="number"
              min={0}
              error={errors.cancellation_notice_minutes?.message}
              {...register("cancellation_notice_minutes", num)}
            />
            <label className="flex items-center gap-2 self-end pb-2 text-sm">
              <input type="checkbox" {...register("auto_confirm_bookings")} />
              Confirm new bookings automatically
            </label>
          </div>
        </Card>
        <Button type="submit" disabled={update.isPending || !isDirty}>
          {update.isPending ? "Saving…" : "Save settings"}
        </Button>
      </form>
    </div>
  );
}
