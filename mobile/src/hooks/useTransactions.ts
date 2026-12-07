/**
 * TanStack Query hooks for transactions (infinite list + CRUD mutations).
 * Phase 5: the first page is served through the offline read cache, so the
 * list shows the latest known page 1 when the device is offline; deeper
 * pages require network (an honest limitation — only page 1 is cached).
 */
import { useState } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createTransaction,
  deleteTransaction,
  fetchTransaction,
  fetchTransactions,
  updateTransaction,
  type TransactionFilters,
  type TransactionInput,
} from "../api/transactions";
import { readThrough } from "../offline/readCache";
import { BUDGET_KEYS } from "./useBudgets";
import { STATS_KEYS } from "./useStats";

export const TRANSACTION_KEYS = {
  all: ["transactions"] as const,
  list: (filters: TransactionFilters) => ["transactions", filters] as const,
  detail: (id: string) => ["transactions", "detail", id] as const,
};

/** Stable cache key for the first page of a filtered list. */
function firstPageCacheKey(filters: TransactionFilters): string {
  const stable = Object.keys(filters)
    .filter((key) => key !== "page" && key !== "pageSize")
    .sort()
    .map((key) => [key, filters[key as keyof TransactionFilters]])
    .map(([key, value]) => `${String(key)}=${String(value ?? "")}`)
    .join("&");
  return `transactions:p1:${stable}`;
}

/** Cached query result plus the offline-cache metadata (Phase 5). */
export type CachedInfiniteQueryResult<T> = T & {
  /** When the served page-1 payload was fetched (epoch ms); null when fresh. */
  cachedAt: number | null;
  /** True when page 1 currently comes from the offline cache. */
  isStale: boolean;
};

export function useTransactionsInfinite(filters: TransactionFilters = {}) {
  const [cachedAt, setCachedAt] = useState<number | null>(null);
  const query = useInfiniteQuery({
    queryKey: TRANSACTION_KEYS.list(filters),
    queryFn: async ({ pageParam }) => {
      if (pageParam === 1) {
        const result = await readThrough(firstPageCacheKey(filters), () =>
          fetchTransactions({ ...filters, page: 1 }),
        );
        setCachedAt(result.source === "cache" ? result.fetchedAt : null);
        return result.data;
      }
      return fetchTransactions({ ...filters, page: pageParam });
    },
    initialPageParam: 1,
    getNextPageParam: (lastPage) =>
      lastPage.page < lastPage.totalPages ? lastPage.page + 1 : undefined,
  });
  const withCache: CachedInfiniteQueryResult<typeof query> = {
    ...query,
    cachedAt,
    isStale: (cachedAt ?? null) !== null,
  };
  return withCache;
}

export function useTransaction(id: string | undefined) {
  return useQuery({
    queryKey: TRANSACTION_KEYS.detail(id ?? "none"),
    queryFn: () => fetchTransaction(id as string),
    enabled: id !== undefined && id.length > 0,
  });
}

export function useCreateTransaction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: TransactionInput) => createTransaction(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: TRANSACTION_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: STATS_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: BUDGET_KEYS.all });
    },
  });
}

export function useUpdateTransaction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, changes }: { id: string; changes: Partial<TransactionInput> }) =>
      updateTransaction(id, changes),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: TRANSACTION_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: STATS_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: BUDGET_KEYS.all });
      void queryClient.invalidateQueries({
        queryKey: TRANSACTION_KEYS.detail(variables.id),
      });
    },
  });
}

export function useDeleteTransaction() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteTransaction(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: TRANSACTION_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: STATS_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: BUDGET_KEYS.all });
    },
  });
}
