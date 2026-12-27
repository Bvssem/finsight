/**
 * TanStack Query hooks for expense reports / notes de frais (Phase 7).
 * The list is a plain infinite query (page 1 is NOT part of the Phase 5
 * offline read cache — reads need network, writes go through the outbox-free
 * direct mutations like the other management screens).
 */
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { File, Paths } from "expo-file-system";
import {
  createExpenseReport,
  deleteExpenseReport,
  downloadExpenseReportPdf,
  fetchExpenseReport,
  fetchExpenseReports,
  submitExpenseReport,
  updateExpenseReport,
  type ExpenseReportFilters,
  type ExpenseReportInput,
} from "../api/expenseReports";
import { TRANSACTION_KEYS } from "./useTransactions";

export const EXPENSE_REPORT_KEYS = {
  all: ["expenseReports"] as const,
  list: (filters: ExpenseReportFilters) => ["expenseReports", "list", filters] as const,
  detail: (id: string) => ["expenseReports", "detail", id] as const,
};

export function useExpenseReports(filters: ExpenseReportFilters = {}) {
  return useInfiniteQuery({
    queryKey: EXPENSE_REPORT_KEYS.list(filters),
    queryFn: ({ pageParam }) => fetchExpenseReports({ ...filters, page: pageParam }),
    initialPageParam: 1,
    getNextPageParam: (lastPage) =>
      lastPage.page < lastPage.totalPages ? lastPage.page + 1 : undefined,
  });
}

export function useExpenseReport(id: string | undefined) {
  return useQuery({
    queryKey: EXPENSE_REPORT_KEYS.detail(id ?? "none"),
    queryFn: () => fetchExpenseReport(id as string),
    enabled: id !== undefined && id.length > 0,
  });
}

export function useCreateExpenseReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: ExpenseReportInput) => createExpenseReport(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: EXPENSE_REPORT_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: TRANSACTION_KEYS.all });
    },
  });
}

export function useUpdateExpenseReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, changes }: { id: string; changes: Partial<ExpenseReportInput> }) =>
      updateExpenseReport(id, changes),
    onSuccess: (_data, variables) => {
      void queryClient.invalidateQueries({ queryKey: EXPENSE_REPORT_KEYS.all });
      void queryClient.invalidateQueries({
        queryKey: EXPENSE_REPORT_KEYS.detail(variables.id),
      });
      void queryClient.invalidateQueries({ queryKey: TRANSACTION_KEYS.all });
    },
  });
}

export function useDeleteExpenseReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => deleteExpenseReport(id),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: EXPENSE_REPORT_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: TRANSACTION_KEYS.all });
    },
  });
}

export function useSubmitExpenseReport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => submitExpenseReport(id),
    onSuccess: (_data, id) => {
      void queryClient.invalidateQueries({ queryKey: EXPENSE_REPORT_KEYS.all });
      void queryClient.invalidateQueries({ queryKey: EXPENSE_REPORT_KEYS.detail(id) });
    },
  });
}

/** Downloads the PDF export and writes it to the app cache directory. */
export function useDownloadExpenseReportPdf() {
  return useMutation({
    mutationFn: async (id: string) => {
      const { bytes, filename } = await downloadExpenseReportPdf(id);
      const file = new File(Paths.cache, filename);
      await file.write(bytes);
      return filename;
    },
  });
}
