import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  employeesApi,
  type ExceptionFilters,
  invitationsApi,
  schedulesApi,
  servicesApi,
  type WeeklyKind,
} from "../../api/staff";
import type {
  EmployeeCreate,
  EmployeeUpdate,
  ExceptionCreate,
  MemberRole,
  ServiceCreate,
  ServiceUpdate,
  WeeklyInterval,
} from "../../api/types";
import { queryKeys } from "../../lib/queryKeys";

const keys = queryKeys.business;

export function useEmployees(b: string) {
  return useQuery({ queryKey: keys.employees(b), queryFn: () => employeesApi.list(b) });
}

export function useEmployee(b: string, id: string) {
  return useQuery({ queryKey: keys.employee(b, id), queryFn: () => employeesApi.get(b, id) });
}

function useInvalidateEmployees(b: string) {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: keys.employees(b) });
}

export function useCreateEmployee(b: string) {
  const invalidate = useInvalidateEmployees(b);
  return useMutation({
    mutationFn: (data: EmployeeCreate) => employeesApi.create(b, data),
    onSuccess: invalidate,
  });
}

export function useUpdateEmployee(b: string, id: string) {
  const invalidate = useInvalidateEmployees(b);
  return useMutation({
    mutationFn: (data: EmployeeUpdate) => employeesApi.update(b, id, data),
    onSuccess: invalidate,
  });
}

export function useSetEmployeeServices(b: string, id: string) {
  const invalidate = useInvalidateEmployees(b);
  return useMutation({
    mutationFn: (serviceIds: string[]) => employeesApi.setServices(b, id, serviceIds),
    onSuccess: invalidate,
  });
}

export function useServices(b: string) {
  return useQuery({ queryKey: keys.services(b), queryFn: () => servicesApi.list(b) });
}

export function useSaveService(b: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, data }: { id?: string; data: ServiceCreate | ServiceUpdate }) =>
      id ? servicesApi.update(b, id, data) : servicesApi.create(b, data as ServiceCreate),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.services(b) }),
  });
}

export function useWeekly(b: string, employeeId: string, kind: WeeklyKind) {
  return useQuery({
    queryKey: keys.weekly(b, employeeId, kind),
    queryFn: () => schedulesApi.weekly(b, employeeId, kind),
  });
}

export function useReplaceWeekly(b: string, employeeId: string, kind: WeeklyKind) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (intervals: WeeklyInterval[]) =>
      schedulesApi.replaceWeekly(b, employeeId, kind, intervals),
    onSuccess: (saved) => queryClient.setQueryData(keys.weekly(b, employeeId, kind), saved),
  });
}

export function useExceptions(b: string, filters: ExceptionFilters) {
  return useQuery({
    queryKey: [...keys.exceptions(b), filters],
    queryFn: () => schedulesApi.exceptions(b, filters),
  });
}

export function useCreateException(b: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: ExceptionCreate) => schedulesApi.createException(b, data),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.exceptions(b) }),
  });
}

export function useDeleteException(b: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => schedulesApi.deleteException(b, id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.exceptions(b) }),
  });
}

export function useInvitations(b: string) {
  return useQuery({ queryKey: keys.invitations(b), queryFn: () => invitationsApi.list(b) });
}

export function useCreateInvitation(b: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (data: { email: string; role: MemberRole; employee_id?: string | null }) =>
      invitationsApi.create(b, data),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.invitations(b) }),
  });
}

export function useRevokeInvitation(b: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => invitationsApi.revoke(b, id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.invitations(b) }),
  });
}
