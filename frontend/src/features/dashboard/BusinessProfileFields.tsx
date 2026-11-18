import type { FieldErrors, UseFormRegister } from "react-hook-form";

import { SelectField, TextAreaField, TextField } from "../../components/ui/fields";
import { browserTimezones } from "../../lib/forms";
import type { ProfileValues } from "./businessForm";

const timezones = browserTimezones();

interface Props {
  register: UseFormRegister<ProfileValues>;
  errors: FieldErrors<ProfileValues>;
}

export function BusinessProfileFields({ register, errors }: Props) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <div className="sm:col-span-2">
        <TextField label="Name" error={errors.name?.message} {...register("name")} />
      </div>
      <div className="sm:col-span-2">
        <TextAreaField
          label="Description"
          error={errors.description?.message}
          {...register("description")}
        />
      </div>
      <SelectField label="Timezone" error={errors.timezone?.message} {...register("timezone")}>
        {timezones.map((zone) => (
          <option key={zone} value={zone}>
            {zone}
          </option>
        ))}
      </SelectField>
      <TextField label="Currency" error={errors.currency?.message} {...register("currency")} />
      <TextField
        label="Address"
        error={errors.address_line1?.message}
        {...register("address_line1")}
      />
      <TextField
        label="Address (line 2)"
        error={errors.address_line2?.message}
        {...register("address_line2")}
      />
      <TextField label="City" error={errors.city?.message} {...register("city")} />
      <TextField label="Region" error={errors.region?.message} {...register("region")} />
      <TextField
        label="Postal code"
        error={errors.postal_code?.message}
        {...register("postal_code")}
      />
      <TextField
        label="Country (2 letters)"
        error={errors.country?.message}
        {...register("country")}
      />
      <TextField label="Phone" error={errors.phone?.message} {...register("phone")} />
      <TextField label="Email" type="email" error={errors.email?.message} {...register("email")} />
      <div className="sm:col-span-2">
        <TextField label="Website" error={errors.website?.message} {...register("website")} />
      </div>
    </div>
  );
}
