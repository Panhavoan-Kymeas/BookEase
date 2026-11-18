import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { usersApi } from "../../api/users";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { FormError } from "../../components/ui/FormError";
import { PageHeader } from "../../components/ui/PageHeader";
import { TextField } from "../../components/ui/fields";
import { applyApiErrors, emptyToNull } from "../../lib/forms";

const profileSchema = z.object({
  full_name: z.string().trim().min(1, "Enter your name").max(200),
  phone: z.string().trim().max(32),
});
const passwordSchema = z.object({
  current_password: z.string().min(1, "Enter your current password"),
  new_password: z.string().min(10, "Use at least 10 characters").max(128),
});

function ProfileForm() {
  const { user, setUser } = useAuth();
  const [message, setMessage] = useState<string | null>(null);
  const form = useForm<z.infer<typeof profileSchema>>({
    resolver: zodResolver(profileSchema),
    defaultValues: { full_name: user?.full_name ?? "", phone: user?.phone ?? "" },
  });
  const mutation = useMutation({
    mutationFn: usersApi.updateMe,
    onSuccess: (updated) => {
      setUser(updated);
      setMessage("Profile saved.");
    },
    onError: (error) => setMessage(applyApiErrors(error, form.setError, ["full_name", "phone"])),
  });
  const { errors } = form.formState;

  return (
    <Card title="Profile">
      <form
        className="space-y-4"
        noValidate
        onSubmit={form.handleSubmit((v) => {
          setMessage(null);
          mutation.mutate(emptyToNull(v));
        })}
      >
        {message && <p className="text-sm text-slate-600">{message}</p>}
        <TextField label="Email" name="email" value={user?.email ?? ""} disabled readOnly />
        <TextField
          label="Full name"
          error={errors.full_name?.message}
          {...form.register("full_name")}
        />
        <TextField label="Phone" error={errors.phone?.message} {...form.register("phone")} />
        <Button type="submit" disabled={mutation.isPending}>
          Save
        </Button>
      </form>
    </Card>
  );
}

function PasswordForm() {
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const form = useForm<z.infer<typeof passwordSchema>>({ resolver: zodResolver(passwordSchema) });
  const mutation = useMutation({
    mutationFn: usersApi.changePassword,
    onSuccess: () => {
      setDone(true);
      form.reset();
    },
    onError: (e) =>
      setError(applyApiErrors(e, form.setError, ["current_password", "new_password"])),
  });
  const { errors } = form.formState;

  return (
    <Card title="Change password">
      <form
        className="space-y-4"
        noValidate
        onSubmit={form.handleSubmit((v) => {
          setError(null);
          setDone(false);
          mutation.mutate(v);
        })}
      >
        <FormError message={error} />
        {done && (
          <p className="text-sm text-emerald-700">
            Password changed. Other sessions were signed out.
          </p>
        )}
        <TextField
          label="Current password"
          type="password"
          autoComplete="current-password"
          error={errors.current_password?.message}
          {...form.register("current_password")}
        />
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          error={errors.new_password?.message}
          {...form.register("new_password")}
        />
        <Button type="submit" disabled={mutation.isPending}>
          Change password
        </Button>
      </form>
    </Card>
  );
}

export function AccountPage() {
  return (
    <div className="max-w-xl space-y-6">
      <PageHeader title="Account" />
      <ProfileForm />
      <PasswordForm />
    </div>
  );
}
