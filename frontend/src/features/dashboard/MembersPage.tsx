import { useAuth } from "../../auth/AuthContext";
import type { MemberRole } from "../../api/types";
import { Button } from "../../components/ui/Button";
import { Card } from "../../components/ui/Card";
import { ErrorState } from "../../components/ui/ErrorState";
import { PageHeader } from "../../components/ui/PageHeader";
import { Spinner } from "../../components/ui/Spinner";
import { useDashboard } from "./BusinessContext";
import { InvitationsCard } from "./InvitationsCard";
import { useChangeMemberRole, useMembers, useRemoveMember } from "./hooks";

const ROLES: MemberRole[] = ["OWNER", "ADMIN", "STAFF"];

export function MembersPage() {
  const { business, role } = useDashboard();
  const { user } = useAuth();
  const members = useMembers(business.id);
  const changeRole = useChangeMemberRole(business.id);
  const remove = useRemoveMember(business.id);
  const isOwner = role === "OWNER";
  const mutationError = changeRole.error ?? remove.error;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Members"
        subtitle="Owners manage roles; owners and admins invite people."
      />
      <InvitationsCard businessId={business.id} isOwner={isOwner} />
      {mutationError && <ErrorState error={mutationError} />}
      <Card>
        {members.isPending && <Spinner />}
        {members.isError && (
          <ErrorState error={members.error} onRetry={() => void members.refetch()} />
        )}
        {members.data && (
          <table className="w-full text-left text-sm">
            <thead className="text-slate-500">
              <tr>
                <th className="py-2">Name</th>
                <th>Email</th>
                <th>Role</th>
                <th />
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {members.data.map((member) => (
                <tr key={member.id}>
                  <td className="py-2">
                    {member.user.full_name}
                    {member.user.id === user?.id && " (you)"}
                  </td>
                  <td className="text-slate-600">{member.user.email}</td>
                  <td>
                    {isOwner ? (
                      <select
                        aria-label={`Role of ${member.user.full_name}`}
                        value={member.role}
                        disabled={changeRole.isPending}
                        onChange={(e) =>
                          changeRole.mutate({
                            memberId: member.id,
                            role: e.target.value as MemberRole,
                          })
                        }
                        className="rounded-md px-2 py-1 ring-1 ring-slate-300"
                      >
                        {ROLES.map((r) => (
                          <option key={r} value={r}>
                            {r}
                          </option>
                        ))}
                      </select>
                    ) : (
                      member.role
                    )}
                  </td>
                  <td className="text-right">
                    {isOwner && (
                      <Button
                        variant="secondary"
                        disabled={remove.isPending}
                        onClick={() => {
                          if (window.confirm(`Remove ${member.user.full_name}?`))
                            remove.mutate(member.id);
                        }}
                      >
                        Remove
                      </Button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </Card>
    </div>
  );
}
