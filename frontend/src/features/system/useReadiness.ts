import { useQuery } from "@tanstack/react-query";

import { getReadiness } from "../../api/health";
import { queryKeys } from "../../lib/queryKeys";

export function useReadiness() {
  return useQuery({
    queryKey: queryKeys.health.readiness,
    queryFn: getReadiness,
    refetchInterval: 30_000,
  });
}
