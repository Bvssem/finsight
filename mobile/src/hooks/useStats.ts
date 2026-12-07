/** TanStack Query hooks for dashboard statistics (Phase 5 offline cache). */
import { fetchStatsSummary } from "../api/stats";
import { useCachedQuery } from "./useCachedQuery";

export const STATS_KEYS = {
  all: ["stats"] as const,
  summary: (months: number) => ["stats", "summary", months] as const,
};

/** Dashboard summary for a window of `months` calendar months (1-12). */
export function useStatsSummary(months: number) {
  return useCachedQuery({
    queryKey: STATS_KEYS.summary(months),
    cacheKey: `stats:summary:${months}`,
    queryFn: () => fetchStatsSummary(months),
  });
}
