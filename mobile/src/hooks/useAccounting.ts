/** TanStack Query hooks for accounting (Sprint 7): chart, journal, statements. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { File, Paths } from "expo-file-system";
import {
  createJournalEntry,
  downloadAccountingXlsx,
  fetchBalanceSheet,
  fetchIncomeStatement,
  fetchJournalEntries,
  fetchLedgerAccounts,
  fetchVatSummary,
  type JournalLineInput,
} from "../api/accounting";

export const ACCOUNTING_KEYS = {
  chart: ["accounting", "chart"] as const,
  journal: (page: number) => ["accounting", "journal", page] as const,
  balanceSheet: (month: string) => ["accounting", "balance-sheet", month] as const,
  incomeStatement: (year: number) => ["accounting", "income-statement", year] as const,
  vat: (year: number) => ["accounting", "vat", year] as const,
};

/** The seeded chart of accounts. */
export function useLedgerAccounts() {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.chart,
    queryFn: () => fetchLedgerAccounts(),
    staleTime: Infinity, // the chart is immutable
  });
}

export function useJournalEntries(page = 1) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.journal(page),
    queryFn: () => fetchJournalEntries(page),
  });
}

export function useCreateJournalEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({
      date,
      lines,
      reference,
      note,
    }: {
      date: string;
      lines: JournalLineInput[];
      reference: string | null;
      note: string | null;
    }) => createJournalEntry(date, lines, reference, note),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["accounting", "journal"] });
      void queryClient.invalidateQueries({ queryKey: ["accounting", "balance-sheet"] });
      void queryClient.invalidateQueries({ queryKey: ["accounting", "income-statement"] });
      void queryClient.invalidateQueries({ queryKey: ["accounting", "vat"] });
    },
  });
}

export function useBalanceSheet(month: string) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.balanceSheet(month),
    queryFn: () => fetchBalanceSheet(month),
  });
}

export function useIncomeStatement(year: number) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.incomeStatement(year),
    queryFn: () => fetchIncomeStatement(year),
  });
}

export function useVatSummary(year: number) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.vat(year),
    queryFn: () => fetchVatSummary(year),
  });
}

/** Downloads one of the accounting Excel exports into the cache directory. */
export function useExportAccountingXlsx() {
  return useMutation({
    mutationFn: async (input: {
      kind: "bilan" | "resultat" | "tva";
      year: number;
      month?: string;
    }) => {
      const { bytes, filename } = await downloadAccountingXlsx(
        input.kind,
        input.year,
        input.month,
      );
      const file = new File(Paths.cache, filename);
      await file.write(bytes);
      return filename;
    },
  });
}
