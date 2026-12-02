/** TanStack Query hooks for dashboard statistics. */
import { useQuery } from "@tanstack/react-query";
import { fetchStatsSummary } from "../api/stats";

export const STATS_KEYS = {
  all: ["stats"] as const,
  summary: (months: number) => ["stats", "summary", months] as const,
};

/** Dashboard summary for a window of `months` calendar months (1-12). */
export function useStatsSummary(months: number) {
  return useQuery({
    queryKey: STATS_KEYS.summary(months),
    queryFn: () => fetchStatsSummary(months),
  });
}
