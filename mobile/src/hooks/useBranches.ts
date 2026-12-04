/** TanStack Query hooks for the branch locator (Sprint 8). */
import { useQuery } from "@tanstack/react-query";
import { fetchBranches, type BranchQuery } from "../api/branches";

export const BRANCH_KEYS = {
  nearby: (query: BranchQuery) => ["branches", "nearby", query] as const,
};

/** Branches/ATMs around a position (nearest first, demo catalog). */
export function useBranches(query: BranchQuery, enabled: boolean) {
  return useQuery({
    queryKey: BRANCH_KEYS.nearby(query),
    queryFn: () => fetchBranches(query),
    enabled,
  });
}
