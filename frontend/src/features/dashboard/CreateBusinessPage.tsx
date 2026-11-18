import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { useNavigate } from "react-router";

import type { BusinessCreate } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { FormError } from "../../components/ui/FormError";
import { PageHeader } from "../../components/ui/PageHeader";
import { applyApiErrors, browserTimezone } from "../../lib/forms";
import { BusinessProfileFields } from "./BusinessProfileFields";
import { PROFILE_FIELDS, profileSchema, type ProfileValues } from "./businessForm";
import { useCreateBusiness } from "./hooks";

/** Drops empty optional fields (create accepts omission, not empty strings). */
function toCreatePayload(values: ProfileValues): BusinessCreate {
  const entries = Object.entries(values).filter(([, value]) => value !== "");
  return Object.fromEntries(entries) as unknown as BusinessCreate;
}

export function CreateBusinessPage() {
  const navigate = useNavigate();
  const create = useCreateBusiness();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<ProfileValues>({
    resolver: zodResolver(profileSchema),
    defaultValues: {
      name: "",
      description: "",
      timezone: browserTimezone(),
      currency: "USD",
      address_line1: "",
      address_line2: "",
      city: "",
      region: "",
      postal_code: "",
      country: "",
      phone: "",
      email: "",
      website: "",
    },
  });

  const onSubmit = handleSubmit((values) => {
    setFormError(null);
    create.mutate(toCreatePayload(values), {
      onSuccess: (business) => navigate(`/dashboard/${business.id}`),
      onError: (error) => setFormError(applyApiErrors(error, setError, PROFILE_FIELDS)),
    });
  });

  return (
    <div className="max-w-2xl">
      <PageHeader title="New business" subtitle="You will be the owner of this business." />
      <Card>
        <form onSubmit={onSubmit} className="space-y-4" noValidate>
          <FormError message={formError} />
          <BusinessProfileFields register={register} errors={errors} />
          <Button type="submit" disabled={create.isPending}>
            {create.isPending ? "Creating…" : "Create business"}
          </Button>
        </form>
      </Card>
    </div>
  );
}
