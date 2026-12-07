/** TanStack Query hooks for the branch locator (Sprint 8, Phase 5 cache). */
import { fetchBranches, type BranchQuery } from "../api/branches";
import { useCachedQuery } from "./useCachedQuery";

export const BRANCH_KEYS = {
  nearby: (query: BranchQuery) => ["branches", "nearby", query] as const,
};

function cacheKey(query: BranchQuery): string {
  return [
    "branches",
    query.lat.toFixed(3),
    query.lng.toFixed(3),
    String(query.radiusKm ?? 100),
    query.type ?? "all",
    query.provider ?? "any",
  ].join(":");
}

/** Branches/ATMs around a position (nearest first, demo catalog, offline-cached). */
export function useBranches(query: BranchQuery, enabled: boolean) {
  return useCachedQuery({
    queryKey: BRANCH_KEYS.nearby(query),
    cacheKey: cacheKey(query),
    queryFn: () => fetchBranches(query),
    enabled,
  });
}
