/** TanStack Query hooks for transactions (infinite list + CRUD mutations). */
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
import { BUDGET_KEYS } from "./useBudgets";
import { STATS_KEYS } from "./useStats";

export const TRANSACTION_KEYS = {
  all: ["transactions"] as const,
  list: (filters: TransactionFilters) => ["transactions", filters] as const,
  detail: (id: string) => ["transactions", "detail", id] as const,
};

export function useTransactionsInfinite(filters: TransactionFilters = {}) {
  return useInfiniteQuery({
    queryKey: TRANSACTION_KEYS.list(filters),
    queryFn: ({ pageParam }) => fetchTransactions({ ...filters, page: pageParam }),
    initialPageParam: 1,
    getNextPageParam: (lastPage) =>
      lastPage.page < lastPage.totalPages ? lastPage.page + 1 : undefined,
  });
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
