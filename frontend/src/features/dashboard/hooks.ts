import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { businessesApi } from "../../api/businesses";
import type { BusinessUpdate, MemberRole } from "../../api/types";
import { usersApi } from "../../api/users";
import { queryKeys } from "../../lib/queryKeys";

export function useMyBusinesses() {
  return useQuery({ queryKey: queryKeys.myBusinesses, queryFn: usersApi.myBusinesses });
}

export function useBusiness(id: string) {
  return useQuery({
    queryKey: queryKeys.business.detail(id),
    queryFn: () => businessesApi.get(id),
  });
}

export function useCreateBusiness() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: businessesApi.create,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.myBusinesses }),
  });
}

export function useUpdateBusiness(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: BusinessUpdate) => businessesApi.update(id, data),
    onSuccess: (business) => {
      queryClient.setQueryData(queryKeys.business.detail(id), business);
      void queryClient.invalidateQueries({ queryKey: queryKeys.myBusinesses });
      void queryClient.invalidateQueries({ queryKey: queryKeys.publicBusinesses.all });
    },
  });
}

export function useMembers(id: string) {
  return useQuery({
    queryKey: queryKeys.business.members(id),
    queryFn: () => businessesApi.members(id),
  });
}

export function useChangeMemberRole(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ memberId, role }: { memberId: string; role: MemberRole }) =>
      businessesApi.changeRole(id, memberId, role),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.business.members(id) }),
  });
}

export function useRemoveMember(id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (memberId: string) => businessesApi.removeMember(id, memberId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: queryKeys.business.members(id) }),
  });
}
