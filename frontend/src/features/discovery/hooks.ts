import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { type DiscoverParams, publicBusinessesApi } from "../../api/businesses";
import { queryKeys } from "../../lib/queryKeys";

export function usePublicBusinesses(params: DiscoverParams) {
  return useQuery({
    queryKey: queryKeys.publicBusinesses.list(params),
    queryFn: () => publicBusinessesApi.list(params),
    placeholderData: keepPreviousData,
  });
}

export function usePublicBusiness(id: string) {
  return useQuery({
    queryKey: queryKeys.publicBusinesses.detail(id),
    queryFn: () => publicBusinessesApi.get(id),
  });
}
