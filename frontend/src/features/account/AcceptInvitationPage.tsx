import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";

import { invitationsApi } from "../../api/staff";
import { useAuth } from "../../auth/AuthContext";
import { Button } from "../../components/ui/Button";
import { ErrorState } from "../../components/ui/ErrorState";
import { queryKeys } from "../../lib/queryKeys";

export function AcceptInvitationPage() {
  const [params] = useSearchParams();
  const token = params.get("token") ?? "";
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const accept = useMutation({
    mutationFn: () => invitationsApi.accept(token),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.myBusinesses }),
  });

  return (
    <div className="mx-auto max-w-md space-y-4">
      <h1 className="text-2xl font-bold">Join a business</h1>
      {!token && <ErrorState error={new Error("This invitation link is incomplete.")} />}
      {token && !accept.isSuccess && (
        <>
          <p className="text-slate-600">
            You are signed in as <strong>{user?.email}</strong>. The invitation must have been sent
            to this address.
          </p>
          {accept.isError && <ErrorState error={accept.error} />}
          <Button onClick={() => accept.mutate()} disabled={accept.isPending}>
            Accept invitation
          </Button>
        </>
      )}
      {accept.isSuccess && (
        <p>
          You joined as {accept.data.role}.{" "}
          <Link to="/dashboard" className="text-indigo-600 hover:underline">
            Go to your dashboard
          </Link>
        </p>
      )}
    </div>
  );
}
