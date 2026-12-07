/**
 * TanStack Query hooks for accounts (list + CRUD mutations).
 *
 * Account balances depend on transactions, and transactions embed account
 * names — every mutation invalidates both query families (plus budgets and
 * stats, which aggregate the same transactions).
 */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createAccount,
  deleteAccount,
  fetchAccount,
  fetchAccounts,
  updateAccount,
  type AccountChanges,
  type AccountInput,
} from "../api/accounts";
import { useCachedQuery } from "./useCachedQuery";
import { BUDGET_KEYS } from "./useBudgets";
import { STATS_KEYS } from "./useStats";
import { TRANSACTION_KEYS } from "./useTransactions";

export const ACCOUNT_KEYS = {
  all: ["accounts"] as const,
  list: (includeArchived: boolean) => ["accounts", "list", includeArchived] as const,
  detail: (id: string) => ["accounts", "detail", id] as const,
};

/** Accounts with live balances; archived ones included when requested. */
export function useAccounts(includeArchived = false) {
  return useCachedQuery({
    queryKey: ACCOUNT_KEYS.list(includeArchived),
    cacheKey: `accounts:list:${includeArchived}`,
    queryFn: () => fetchAccounts({ includeArchived }),
  });
}

/** One account with its live balance (edit screen). */
export function useAccount(id: string | undefined) {
  return useQuery({
    queryKey: ACCOUNT_KEYS.detail(id ?? "none"),
    queryFn: () => fetchAccount(id as string),
    enabled: id !== undefined && id.length > 0,
  });
}

function useInvalidateAccounts() {
  const queryClient = useQueryClient();
  return () => {
    void queryClient.invalidateQueries({ queryKey: ACCOUNT_KEYS.all });
    void queryClient.invalidateQueries({ queryKey: TRANSACTION_KEYS.all });
    void queryClient.invalidateQueries({ queryKey: BUDGET_KEYS.all });
    void queryClient.invalidateQueries({ queryKey: STATS_KEYS.all });
  };
}

export function useCreateAccount() {
  const invalidate = useInvalidateAccounts();
  return useMutation({
    mutationFn: (input: AccountInput) => createAccount(input),
    onSuccess: invalidate,
  });
}

export function useUpdateAccount() {
  const invalidate = useInvalidateAccounts();
  return useMutation({
    mutationFn: ({ id, changes }: { id: string; changes: AccountChanges }) =>
      updateAccount(id, changes),
    onSuccess: invalidate,
  });
}

export function useDeleteAccount() {
  const invalidate = useInvalidateAccounts();
  return useMutation({
    mutationFn: (id: string) => deleteAccount(id),
    onSuccess: invalidate,
  });
}
