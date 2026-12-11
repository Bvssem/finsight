/** TanStack Query hooks for accounting (Sprint 7 + Phase 6): chart, journal,
 * reversals, statements, trial balance, cash-flow, VAT rates, generation. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { File, Paths } from "expo-file-system";
import {
  createJournalEntry,
  downloadAccountingPdf,
  downloadAccountingXlsx,
  fetchBalanceSheet,
  fetchCashFlow,
  fetchIncomeStatement,
  fetchJournalEntries,
  fetchLedgerAccounts,
  fetchTrialBalance,
  fetchVatRates,
  fetchVatSummary,
  generateEntries,
  reverseJournalEntry,
  type GenerateEntriesInput,
  type JournalLineInput,
} from "../api/accounting";

export const ACCOUNTING_KEYS = {
  chart: ["accounting", "chart"] as const,
  journal: (page: number, entityId: string | null) =>
    ["accounting", "journal", page, entityId ?? "all"] as const,
  balanceSheet: (month: string, entityId: string | null) =>
    ["accounting", "balance-sheet", month, entityId ?? "all"] as const,
  incomeStatement: (year: number, entityId: string | null) =>
    ["accounting", "income-statement", year, entityId ?? "all"] as const,
  vat: (year: number, entityId: string | null) =>
    ["accounting", "vat", year, entityId ?? "all"] as const,
  trialBalance: (month: string, entityId: string | null) =>
    ["accounting", "trial-balance", month, entityId ?? "all"] as const,
  cashFlow: (months: number, entityId: string | null) =>
    ["accounting", "cash-flow", months, entityId ?? "all"] as const,
  vatRates: ["accounting", "vat-rates"] as const,
};

/** The seeded chart of accounts. */
export function useLedgerAccounts() {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.chart,
    queryFn: () => fetchLedgerAccounts(),
    staleTime: Infinity, // the chart is immutable
  });
}

/** The user's configurable VAT rates (defaults to 7/13/19). */
export function useVatRates() {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.vatRates,
    queryFn: () => fetchVatRates(),
    staleTime: 5 * 60 * 1000,
  });
}

export function useJournalEntries(page = 1, entityId: string | null = null) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.journal(page, entityId),
    queryFn: () => fetchJournalEntries(page, 20, entityId),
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
      entityId,
    }: {
      date: string;
      lines: JournalLineInput[];
      reference: string | null;
      note: string | null;
      entityId?: string | null;
    }) => createJournalEntry(date, lines, reference, note, entityId ?? null),
    onSuccess: () => {
      invalidateAccountingQueries(queryClient);
    },
  });
}

/** Extourne: reverse one entry (mirrored lines, two-way links). */
export function useReverseJournalEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ entryId, date }: { entryId: string; date?: string }) =>
      reverseJournalEntry(entryId, { date }),
    onSuccess: () => {
      invalidateAccountingQueries(queryClient);
    },
  });
}

/** Generate journal entries from transactions (idempotent). */
export function useGenerateEntries() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: GenerateEntriesInput) => generateEntries(input),
    onSuccess: () => {
      invalidateAccountingQueries(queryClient);
    },
  });
}

export function useBalanceSheet(month: string, entityId: string | null = null) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.balanceSheet(month, entityId),
    queryFn: () => fetchBalanceSheet(month, entityId),
  });
}

export function useIncomeStatement(year: number, entityId: string | null = null) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.incomeStatement(year, entityId),
    queryFn: () => fetchIncomeStatement(year, entityId),
  });
}

export function useVatSummary(year: number, entityId: string | null = null) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.vat(year, entityId),
    queryFn: () => fetchVatSummary(year, entityId),
  });
}

export function useTrialBalance(month: string, entityId: string | null = null) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.trialBalance(month, entityId),
    queryFn: () => fetchTrialBalance(month, entityId),
  });
}

export function useCashFlow(months = 6, entityId: string | null = null) {
  return useQuery({
    queryKey: ACCOUNTING_KEYS.cashFlow(months, entityId),
    queryFn: () => fetchCashFlow(months, entityId),
  });
}

function invalidateAccountingQueries(queryClient: {
  invalidateQueries: (options: { queryKey: string[] }) => Promise<void>;
}) {
  void queryClient.invalidateQueries({ queryKey: ["accounting", "journal"] });
  void queryClient.invalidateQueries({ queryKey: ["accounting", "balance-sheet"] });
  void queryClient.invalidateQueries({ queryKey: ["accounting", "income-statement"] });
  void queryClient.invalidateQueries({ queryKey: ["accounting", "vat"] });
  void queryClient.invalidateQueries({ queryKey: ["accounting", "trial-balance"] });
  void queryClient.invalidateQueries({ queryKey: ["accounting", "cash-flow"] });
}

export type ExportFormat = "xlsx" | "pdf";

/** Downloads one of the accounting exports into the cache directory. */
export function useExportAccounting(format: ExportFormat) {
  return useMutation({
    mutationFn: async (input: {
      kind: "bilan" | "resultat" | "tva" | "balance";
      year: number;
      month?: string;
      entityId?: string | null;
    }) => {
      if (input.kind === "balance") {
        // The trial balance ships as Excel only.
        const { bytes, filename } = await downloadAccountingXlsx(
          "balance",
          input.year,
          input.month,
          input.entityId ?? null,
        );
        const file = new File(Paths.cache, filename);
        await file.write(bytes);
        return filename;
      }
      const { bytes, filename } =
        format === "pdf"
          ? await downloadAccountingPdf(input.kind, input.year, input.month, input.entityId ?? null)
          : await downloadAccountingXlsx(
              input.kind,
              input.year,
              input.month,
              input.entityId ?? null,
            );
      const file = new File(Paths.cache, filename);
      await file.write(bytes);
      return filename;
    },
  });
}
