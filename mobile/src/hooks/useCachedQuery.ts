/**
 * useQuery wrapper with the Phase 5 offline read cache.
 *
 * Identical to a plain query while online; when the request never reaches
 * the server the last cached payload is served and the extra `cachedAt` /
 * `isStale` fields let screens surface a "local data" banner.
 */
import { useState } from "react";
import { useQuery, type UseQueryResult } from "@tanstack/react-query";
import { readThrough } from "../offline/readCache";

/** A standard query result plus the offline-cache metadata. */
export type CachedQueryResult<T> = UseQueryResult<T, Error> & {
  /** When the served payload was fetched (epoch ms); null when from network. */
  cachedAt: number | null;
  /** True when the current data comes from the offline cache. */
  isStale: boolean;
};

interface CachedQueryOptions<T> {
  /** React Query cache key (existing per-hook key factories). */
  queryKey: readonly unknown[];
  /** Stable offline-cache key — include every request-shaping parameter. */
  cacheKey: string;
  queryFn: () => Promise<T>;
  enabled?: boolean;
  /** Phase 6: pass-through for immutable payloads (e.g. the chart). */
  staleTime?: number;
}

/** Cached read-through query for simple (non-paginated) GET requests. */
export function useCachedQuery<T>(options: CachedQueryOptions<T>): CachedQueryResult<T> {
  const { queryKey, cacheKey, queryFn, enabled, staleTime } = options;
  const [cachedAt, setCachedAt] = useState<number | null>(null);
  const query = useQuery<T>({
    queryKey,
    queryFn: async () => {
      const result = await readThrough(cacheKey, queryFn);
      setCachedAt(result.source === "cache" ? result.fetchedAt : null);
      return result.data;
    },
    ...(enabled !== undefined ? { enabled } : {}),
    ...(staleTime !== undefined ? { staleTime } : {}),
  });
  return {
    ...query,
    cachedAt,
    isStale: (cachedAt ?? null) !== null,
  };
}
