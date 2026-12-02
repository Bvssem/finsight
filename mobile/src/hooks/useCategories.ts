/** TanStack Query hooks for categories. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  createCategory,
  deleteCategory,
  fetchCategories,
  type CategoryInput,
} from "../api/categories";
import type { TransactionType } from "../api/types";
import { STATS_KEYS } from "./useStats";

export const CATEGORY_KEYS = {
  all: ["categories"] as const,
  list: (kind?: TransactionType) => ["categories", { kind: kind ?? null }] as const,
};

export function useCategories(kind?: TransactionType) {
  return useQuery({
    queryKey: CATEGORY_KEYS.list(kind),
    queryFn: () => fetchCategories(kind),
  });
}

export function useCreateCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: CategoryInput) => createCategory(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CATEGORY_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: STATS_KEYS.all });
    },
  });
}

export function useDeleteCategory() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteCategory(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CATEGORY_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: STATS_KEYS.all });
    },
  });
}
