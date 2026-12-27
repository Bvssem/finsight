/** Accounting API calls (Sprint 7 + Phase 6): chart, journal, reversals,
 * statements, trial balance, configurable VAT rates, xlsx/pdf exports. */
import { apiGet, apiGetBinary, apiPost, apiPut } from "./client";
import type {
  BalanceSheet,
  IncomeStatement,
  JournalEntry,
  LedgerAccount,
  CashFlow,
  TrialBalance,
  VatSummary,
} from "./types";

interface ApiLedgerAccountDto {
  id: string;
  code: string;
  name: string;
  type: LedgerAccount["type"];
}

interface ApiJournalLineDto {
  account_id: string;
  code: string;
  name: string;
  label: string | null;
  debit: string;
  credit: string;
  vat_rate: number | null;
  vat_amount: string | null;
}

interface ApiJournalEntryDto {
  id: string;
  date: string;
  reference: string | null;
  note: string | null;
  lines: ApiJournalLineDto[];
  total: string;
  reversal_of: string | null;
  reversed_by: string | null;
  created_at: string;
  version: number;
}

export interface JournalLineInput {
  accountId: string;
  label?: string | null;
  debit?: string;
  credit?: string;
  vatRate?: number | null;
  vatAmount?: string | null;
}

function toJournalEntry(dto: ApiJournalEntryDto): JournalEntry {
  return {
    id: dto.id,
    date: dto.date,
    reference: dto.reference,
    note: dto.note,
    lines: dto.lines.map((line) => ({
      accountId: line.account_id,
      code: line.code,
      name: line.name,
      label: line.label,
      debit: line.debit,
      credit: line.credit,
      vatRate: line.vat_rate,
      vatAmount: line.vat_amount,
    })),
    total: dto.total,
    reversalOf: dto.reversal_of ?? null,
    reversedBy: dto.reversed_by ?? null,
    createdAt: dto.created_at,
    version: dto.version,
  };
}

/** The user's chart of accounts (seeded at registration), ordered by code. */
export function fetchLedgerAccounts(): Promise<LedgerAccount[]> {
  return apiGet<{ items: ApiLedgerAccountDto[] }>("/api/v1/accounting/accounts").then((dto) =>
    dto.items.map((item) => ({ ...item })),
  );
}

/** Append one balanced double-entry to the immutable journal. */
export function createJournalEntry(
  date: string,
  lines: JournalLineInput[],
  reference: string | null = null,
  note: string | null = null,
): Promise<JournalEntry> {
  return apiPost<ApiJournalEntryDto>("/api/v1/journal-entries", {
    date,
    reference,
    note,
    lines: lines.map((line) => ({
      account_id: line.accountId,
      label: line.label ?? null,
      debit: line.debit ?? "0.000",
      credit: line.credit ?? "0.000",
      vat_rate: line.vatRate ?? null,
      vat_amount: line.vatAmount ?? null,
    })),
  }).then(toJournalEntry);
}

/** Phase 6: append the mirror entry that nullifies an earlier one (extourne). */
export function reverseJournalEntry(entryId: string): Promise<JournalEntry> {
  return apiPost<ApiJournalEntryDto>(`/api/v1/journal-entries/${entryId}/reverse`).then(
    toJournalEntry,
  );
}

/** Phase 6: the user's configurable VAT rates (defaults to 7/13/19). */
export function fetchVatRates(): Promise<number[]> {
  return apiGet<{ rates: number[] }>("/api/v1/accounting/vat/rates").then((dto) => dto.rates);
}

/** Phase 6: replace the user's VAT rates (audited; applies to new entries). */
export function updateVatRates(rates: number[]): Promise<number[]> {
  return apiPut<{ rates: number[] }>("/api/v1/accounting/vat/rates", { rates }).then(
    (dto) => dto.rates,
  );
}

/** List the user's journal entries, newest first. */
export function fetchJournalEntries(
  page = 1,
  pageSize = 20,
): Promise<{
  items: JournalEntry[];
  total: number;
  totalPages: number;
}> {
  return apiGet<{
    items: ApiJournalEntryDto[];
    page: number;
    page_size: number;
    total: number;
    total_pages: number;
  }>(`/api/v1/journal-entries?page=${page}&page_size=${pageSize}`).then((dto) => ({
    items: dto.items.map(toJournalEntry),
    total: dto.total,
    totalPages: dto.total_pages,
  }));
}

interface ApiStatementLineDto {
  code: string;
  name: string;
  balance: string;
}

function toStatementLines(rows: ApiStatementLineDto[]): BalanceSheet["assets"] {
  return rows.map((row) => ({ ...row }));
}

/** Balance sheet (bilan) as of a month end. */
export function fetchBalanceSheet(month: string): Promise<BalanceSheet> {
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/balance-sheet?month=${month}`).then(
    (dto) => {
      const raw = dto as {
        month: string;
        month_title: string;
        currency: string;
        period: { date_from: string; date_to: string };
        assets: ApiStatementLineDto[];
        liabilities: ApiStatementLineDto[];
        equity: ApiStatementLineDto[];
        result: { income: string; expenses: string; net: string };
        totals: {
          assets: string;
          liabilities: string;
          equity: string;
          liabilities_and_equity: string;
        };
        balanced: boolean;
      };
      return {
        month: raw.month,
        monthTitle: raw.month_title,
        currency: raw.currency,
        period: { dateFrom: raw.period.date_from, dateTo: raw.period.date_to },
        assets: toStatementLines(raw.assets),
        liabilities: toStatementLines(raw.liabilities),
        equity: toStatementLines(raw.equity),
        result: { ...raw.result },
        totals: {
          assets: raw.totals.assets,
          liabilities: raw.totals.liabilities,
          equity: raw.totals.equity,
          liabilitiesAndEquity: raw.totals.liabilities_and_equity,
        },
        balanced: raw.balanced,
      };
    },
  );
}

/** Income statement (compte de résultat) for one year. */
export function fetchIncomeStatement(year: number): Promise<IncomeStatement> {
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/income-statement?year=${year}`).then(
    (dto) => {
      const raw = dto as {
        year: number;
        currency: string;
        period: { date_from: string; date_to: string };
        income: ApiStatementLineDto[];
        expenses: ApiStatementLineDto[];
        totals: { income: string; expenses: string; net: string };
      };
      return {
        year: raw.year,
        currency: raw.currency,
        period: { dateFrom: raw.period.date_from, dateTo: raw.period.date_to },
        income: toStatementLines(raw.income),
        expenses: toStatementLines(raw.expenses),
        totals: { ...raw.totals },
      };
    },
  );
}

/** Annual VAT summary with the quarterly grid. */
export function fetchVatSummary(year: number): Promise<VatSummary> {
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/vat?year=${year}`).then((dto) => {
    const raw = dto as {
      year: number;
      currency: string;
      period: { date_from: string; date_to: string };
      rates: {
        rate: number;
        base_collected: string;
        vat_collected: string;
        base_deductible: string;
        vat_deductible: string;
      }[];
      quarters: { quarter: number; collected: string; deductible: string; payable: string }[];
      totals: { collected: string; deductible: string; payable: string };
    };
    return {
      year: raw.year,
      currency: raw.currency,
      period: { dateFrom: raw.period.date_from, dateTo: raw.period.date_to },
      rates: raw.rates.map((line) => ({
        rate: line.rate,
        baseCollected: line.base_collected,
        vatCollected: line.vat_collected,
        baseDeductible: line.base_deductible,
        vatDeductible: line.vat_deductible,
      })),
      quarters: raw.quarters.map((line) => ({ ...line })),
      totals: { ...raw.totals },
    };
  });
}

/** Trial balance (balance générale) as of a month end — every chart account. */
export function fetchTrialBalance(month: string): Promise<TrialBalance> {
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/trial-balance?month=${month}`).then(
    (dto) => {
      const raw = dto as {
        month: string;
        month_title: string;
        currency: string;
        period: { date_from: string; date_to: string };
        items: {
          id: string;
          code: string;
          name: string;
          type: string;
          debit: string;
          credit: string;
        }[];
        totals: { debit: string; credit: string };
        balanced: boolean;
      };
      return {
        month: raw.month,
        monthTitle: raw.month_title,
        currency: raw.currency,
        period: { dateFrom: raw.period.date_from, dateTo: raw.period.date_to },
        items: raw.items.map((line) => ({ ...line })),
        totals: { ...raw.totals },
        balanced: raw.balanced,
      };
    },
  );
}

/** Phase 7 (F10): cash-flow report (6 complete months before ``month`` + forecast). */
export function fetchCashFlow(month: string): Promise<CashFlow> {
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/cash-flow?month=${month}`).then(
    (dto) => {
      const raw = dto as {
        month: string;
        month_title: string;
        currency: string;
        opening_balance: string;
        closing_balance: string;
        months: {
          month: string;
          month_title: string;
          inflow: string;
          outflow: string;
          net: string;
          closing: string;
        }[];
        forecast: {
          month: string;
          month_title: string;
          method: string;
          net_flow: string;
          expected_closing: string;
        };
      };
      return {
        month: raw.month,
        monthTitle: raw.month_title,
        currency: raw.currency,
        openingBalance: raw.opening_balance,
        closingBalance: raw.closing_balance,
        months: raw.months.map((m) => ({
          month: m.month,
          monthTitle: m.month_title,
          inflow: m.inflow,
          outflow: m.outflow,
          net: m.net,
          closing: m.closing,
        })),
        forecast: {
          month: raw.forecast.month,
          monthTitle: raw.forecast.month_title,
          method: raw.forecast.method,
          netFlow: raw.forecast.net_flow,
          expectedClosing: raw.forecast.expected_closing,
        },
      };
    },
  );
}

/** Download one of the accounting Excel exports (raw bytes). */
export async function downloadAccountingXlsx(
  kind: "bilan" | "resultat" | "tva" | "balance" | "tresorerie",
  year: number,
  month?: string,
): Promise<{ bytes: ArrayBuffer; filename: string }> {
  const path =
    kind === "bilan"
      ? `/api/v1/accounting/balance-sheet.xlsx?month=${month ?? `${year}-12`}`
      : kind === "resultat"
        ? `/api/v1/accounting/income-statement.xlsx?year=${year}`
        : kind === "tva"
          ? `/api/v1/accounting/vat.xlsx?year=${year}`
          : kind === "tresorerie"
            ? `/api/v1/accounting/cash-flow.xlsx?month=${month ?? `${year}-12`}`
            : `/api/v1/accounting/trial-balance.xlsx?month=${month ?? `${year}-12`}`;
  const bytes = await apiGetBinary(path);
  const stamp =
    kind === "bilan" || kind === "balance" || kind === "tresorerie"
      ? (month ?? `${year}-12`)
      : String(year);
  return { bytes, filename: `${kind}-${stamp}.xlsx` };
}

/** Phase 6: download one of the three statement PDFs (raw bytes). */
export async function downloadAccountingPdf(
  kind: "bilan" | "resultat" | "tva" | "tresorerie",
  year: number,
  month?: string,
): Promise<{ bytes: ArrayBuffer; filename: string }> {
  const path =
    kind === "bilan"
      ? `/api/v1/accounting/balance-sheet.pdf?month=${month ?? `${year}-12`}`
      : kind === "resultat"
        ? `/api/v1/accounting/income-statement.pdf?year=${year}`
        : kind === "tresorerie"
          ? `/api/v1/accounting/cash-flow.pdf?month=${month ?? `${year}-12`}`
          : `/api/v1/accounting/vat.pdf?year=${year}`;
  const bytes = await apiGetBinary(path);
  const stamp = kind === "bilan" || kind === "tresorerie" ? (month ?? `${year}-12`) : String(year);
  return { bytes, filename: `${kind}-${stamp}.pdf` };
}
