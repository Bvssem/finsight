/** TanStack Query hooks for budgets (monthly list + CRUD mutations). */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createBudget,
  deleteBudget,
  fetchBudget,
  fetchBudgets,
  updateBudget,
  type BudgetChanges,
  type BudgetInput,
} from "../api/budgets";
import { useCachedQuery } from "./useCachedQuery";

export const BUDGET_KEYS = {
  all: ["budgets"] as const,
  list: (month: string) => ["budgets", "list", month] as const,
  detail: (id: string) => ["budgets", "detail", id] as const,
};

/** Budgets of one "YYYY-MM" month, each with live progress. */
export function useBudgets(month: string) {
  return useCachedQuery({
    queryKey: BUDGET_KEYS.list(month),
    cacheKey: `budgets:list:${month}`,
    queryFn: () => fetchBudgets(month),
  });
}

/** One budget with its progress (edit screen). */
export function useBudget(id: string | undefined) {
  return useQuery({
    queryKey: BUDGET_KEYS.detail(id ?? "none"),
    queryFn: () => fetchBudget(id as string),
    enabled: id !== undefined && id.length > 0,
  });
}

export function useCreateBudget() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: BudgetInput) => createBudget(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: BUDGET_KEYS.all });
    },
  });
}

export function useUpdateBudget() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, changes }: { id: string; changes: BudgetChanges }) =>
      updateBudget(id, changes),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: BUDGET_KEYS.all });
      void queryClient.invalidateQueries({
        queryKey: BUDGET_KEYS.detail(variables.id),
      });
    },
  });
}

export function useDeleteBudget() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteBudget(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: BUDGET_KEYS.all });
    },
  });
}
