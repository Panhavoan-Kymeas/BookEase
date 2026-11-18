import { useState } from "react";

import type { InvitationCreated, MemberRole } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { Spinner } from "../../components/ui/Spinner";
import { useCreateInvitation, useInvitations, useRevokeInvitation } from "./staffHooks";

export function InvitationsCard({ businessId, isOwner }: { businessId: string; isOwner: boolean }) {
  const invitations = useInvitations(businessId);
  const create = useCreateInvitation(businessId);
  const revoke = useRevokeInvitation(businessId);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<MemberRole>("STAFF");
  const [created, setCreated] = useState<InvitationCreated | null>(null);
  const link = created && `${window.location.origin}/invitations/accept?token=${created.token}`;

  return (
    <Card title="Invitations">
      <form
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate(
            { email, role },
            {
              onSuccess: (inv) => {
                setCreated(inv);
                setEmail("");
              },
            },
          );
        }}
      >
        <input
          type="email"
          required
          aria-label="Email"
          placeholder="colleague@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="min-w-56 flex-1 rounded-md px-3 py-2 text-sm ring-1 ring-slate-300"
        />
        <select
          aria-label="Role"
          value={role}
          onChange={(e) => setRole(e.target.value as MemberRole)}
          className="rounded-md px-2 py-2 text-sm ring-1 ring-slate-300"
        >
          <option value="STAFF">Staff</option>
          {isOwner && <option value="ADMIN">Admin</option>}
        </select>
        <Button type="submit" disabled={create.isPending}>
          Invite
        </Button>
      </form>
      {create.isError && (
        <div className="mt-2">
          <ErrorState error={create.error} />
        </div>
      )}
      {link && (
        <div className="mt-3 rounded-md bg-amber-50 p-3 text-sm">
          <p className="font-medium">Share this link with {created?.email} (shown only once):</p>
          <code className="mt-1 block break-all text-xs">{link}</code>
          <p className="mt-1 text-xs text-slate-600">Email delivery arrives with notifications.</p>
        </div>
      )}
      <div className="mt-4">
        {invitations.isPending && <Spinner />}
        {invitations.data && invitations.data.length > 0 && (
          <ul className="divide-y divide-slate-100 text-sm">
            {invitations.data.map((inv) => (
              <li key={inv.id} className="flex items-center justify-between py-2">
                <span>
                  {inv.email} · {inv.role} · <span className="text-slate-500">{inv.status}</span>
                </span>
                {inv.status === "PENDING" && (
                  <button
                    type="button"
                    className="text-xs text-red-600 hover:underline"
                    onClick={() => revoke.mutate(inv.id)}
                  >
                    revoke
                  </button>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}
