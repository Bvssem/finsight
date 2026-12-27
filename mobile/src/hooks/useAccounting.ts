/**
 * TanStack Query hooks for accounting (Sprint 7 + Phase 6): chart, journal,
 * statements. Phase 6: the read-only family runs through the offline read
 * cache (useCachedQuery) and the journal list became an infinite query whose
 * first page is cached — deeper pages need network (like transactions).
 */
import { useState } from "react";
import { useInfiniteQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { File, Paths } from "expo-file-system";
import {
  createJournalEntry,
  downloadAccountingPdf,
  downloadAccountingXlsx,
  fetchBalanceSheet,
  fetchIncomeStatement,
  fetchJournalEntries,
  fetchLedgerAccounts,
  fetchCashFlow,
  fetchTrialBalance,
  fetchVatRates,
  fetchVatSummary,
  reverseJournalEntry,
  updateVatRates,
  type JournalLineInput,
} from "../api/accounting";
import { readThrough } from "../offline/readCache";
import { useCachedQuery } from "./useCachedQuery";

export const ACCOUNTING_KEYS = {
  chart: ["accounting", "chart"] as const,
  journalList: ["accounting", "journal", "list"] as const,
  balanceSheet: (month: string) => ["accounting", "balance-sheet", month] as const,
  incomeStatement: (year: number) => ["accounting", "income-statement", year] as const,
  vat: (year: number) => ["accounting", "vat", year] as const,
  trialBalance: (month: string) => ["accounting", "trial-balance", month] as const,
  cashFlow: (month: string) => ["accounting", "cash-flow", month] as const,
  vatRates: ["accounting", "vat-rates"] as const,
};

/** The seeded chart of accounts (immutable, so the payload is cached offline). */
export function useLedgerAccounts() {
  return useCachedQuery({
    queryKey: ACCOUNTING_KEYS.chart,
    cacheKey: "accounting:chart",
    queryFn: () => fetchLedgerAccounts(),
    staleTime: Infinity, // the chart is immutable
  });
}

/**
 * Journal list: an infinite query. Page 1 is served through the offline read
 * cache (deeper pages need network — same honest limit as transactions).
 */
export function useJournalEntries() {
  const [cachedAt, setCachedAt] = useState<number | null>(null);
  const query = useInfiniteQuery({
    queryKey: ACCOUNTING_KEYS.journalList,
    queryFn: async ({ pageParam }) => {
      if (pageParam === 1) {
        const result = await readThrough("accounting:journal:p1", () => fetchJournalEntries(1));
        setCachedAt(result.source === "cache" ? result.fetchedAt : null);
        return result.data;
      }
      return fetchJournalEntries(pageParam);
    },
    initialPageParam: 1,
    getNextPageParam: (lastPage, pages) =>
      pages.length < lastPage.totalPages ? pages.length + 1 : undefined,
  });
  return { ...query, cachedAt, isStale: cachedAt !== null };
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
      void queryClient.invalidateQueries({ queryKey: ["accounting", "trial-balance"] });
    },
  });
}

/** Phase 6: append the mirror entry that nullifies an earlier one (extourne). */
export function useReverseJournalEntry() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (entryId: string) => reverseJournalEntry(entryId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["accounting", "journal"] });
      void queryClient.invalidateQueries({ queryKey: ["accounting", "balance-sheet"] });
      void queryClient.invalidateQueries({ queryKey: ["accounting", "income-statement"] });
      void queryClient.invalidateQueries({ queryKey: ["accounting", "vat"] });
      void queryClient.invalidateQueries({ queryKey: ["accounting", "trial-balance"] });
    },
  });
}

/** Balance sheet (bilan) as of a month end — cached for offline. */
export function useBalanceSheet(month: string) {
  return useCachedQuery({
    queryKey: ACCOUNTING_KEYS.balanceSheet(month),
    cacheKey: `accounting:balance-sheet:${month}`,
    queryFn: () => fetchBalanceSheet(month),
  });
}

/** Income statement (compte de résultat) for one year — cached for offline. */
export function useIncomeStatement(year: number) {
  return useCachedQuery({
    queryKey: ACCOUNTING_KEYS.incomeStatement(year),
    cacheKey: `accounting:income-statement:${year}`,
    queryFn: () => fetchIncomeStatement(year),
  });
}

/** Annual VAT summary with the quarterly grid — cached for offline. */
export function useVatSummary(year: number) {
  return useCachedQuery({
    queryKey: ACCOUNTING_KEYS.vat(year),
    cacheKey: `accounting:vat:${year}`,
    queryFn: () => fetchVatSummary(year),
  });
}

/** Phase 6: trial balance (balance générale) as of a month end — cached. */
export function useTrialBalance(month: string) {
  return useCachedQuery({
    queryKey: ACCOUNTING_KEYS.trialBalance(month),
    cacheKey: `accounting:trial-balance:${month}`,
    queryFn: () => fetchTrialBalance(month),
  });
}

/** Phase 7 (F10): cash-flow report of the 6 months before ``month`` + forecast — cached. */
export function useCashFlow(month: string) {
  return useCachedQuery({
    queryKey: ACCOUNTING_KEYS.cashFlow(month),
    cacheKey: `accounting:cash-flow:${month}`,
    queryFn: () => fetchCashFlow(month),
  });
}

/** Phase 6: the user's configurable VAT rates (drives the journal form chips). */
export function useVatRates() {
  return useCachedQuery({
    queryKey: ACCOUNTING_KEYS.vatRates,
    cacheKey: "accounting:vat-rates",
    queryFn: () => fetchVatRates(),
    staleTime: Infinity, // rates only change through the editor below
  });
}

/** Phase 6: replace the user's VAT rates (audited; applies to new entries). */
export function useUpdateVatRates() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (rates: number[]) => updateVatRates(rates),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ACCOUNTING_KEYS.vatRates });
    },
  });
}

/** Phase 6: download one of the three statement PDFs into the cache directory. */
export function useExportAccountingPdf() {
  return useMutation({
    mutationFn: async (input: {
      kind: "bilan" | "resultat" | "tva" | "tresorerie";
      year: number;
      month?: string;
    }) => {
      const { bytes, filename } = await downloadAccountingPdf(input.kind, input.year, input.month);
      const file = new File(Paths.cache, filename);
      await file.write(bytes);
      return filename;
    },
  });
}

/** Downloads one of the accounting Excel exports into the cache directory. */
export function useExportAccountingXlsx() {
  return useMutation({
    mutationFn: async (input: {
      kind: "bilan" | "resultat" | "tva" | "balance" | "tresorerie";
      year: number;
      month?: string;
    }) => {
      const { bytes, filename } = await downloadAccountingXlsx(input.kind, input.year, input.month);
      const file = new File(Paths.cache, filename);
      await file.write(bytes);
      return filename;
    },
  });
}
