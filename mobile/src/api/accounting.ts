/** Accounting API calls (Sprint 7 + Phase 6): chart, journal, reversals,
 * statements, trial balance, cash-flow, VAT rates, generation, exports. */
import { apiGet, apiGetBinary, apiPost, apiPut } from "./client";
import type {
  BalanceSheet,
  CashFlowReport,
  GenerateEntriesResult,
  IncomeStatement,
  JournalEntry,
  LedgerAccount,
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
  entity_id: string | null;
  lines: ApiJournalLineDto[];
  total: string;
  reversal_of: string | null;
  reversed_by: string | null;
  transaction_id: string | null;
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

export interface ReversalOptions {
  date?: string;
  reference?: string | null;
  note?: string | null;
}

export interface CategoryMappingInput {
  categoryId: string;
  ledgerAccountId: string;
}

export interface AccountMappingInput {
  accountId: string;
  ledgerAccountId: string;
}

export interface GenerateEntriesInput {
  mapping: CategoryMappingInput[];
  accountMapping?: AccountMappingInput[];
  dateFrom?: string | null;
  dateTo?: string | null;
}

function toJournalEntry(dto: ApiJournalEntryDto): JournalEntry {
  return {
    id: dto.id,
    date: dto.date,
    reference: dto.reference,
    note: dto.note,
    entityId: dto.entity_id,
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
    reversalOf: dto.reversal_of,
    reversedBy: dto.reversed_by,
    transactionId: dto.transaction_id,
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

/** The user's configurable VAT rates (defaults to 7/13/19). */
export function fetchVatRates(): Promise<number[]> {
  return apiGet<{ rates: number[] }>("/api/v1/accounting/vat/rates").then((dto) => dto.rates);
}

/** Replace the user's VAT rates (audited; applies to new entries). */
export function updateVatRates(rates: number[]): Promise<number[]> {
  return apiPut<{ rates: number[] }>("/api/v1/accounting/vat/rates", { rates }).then(
    (dto) => dto.rates,
  );
}

/** Append one balanced double-entry to the immutable journal. */
export function createJournalEntry(
  date: string,
  lines: JournalLineInput[],
  reference: string | null = null,
  note: string | null = null,
  entityId: string | null = null,
): Promise<JournalEntry> {
  return apiPost<ApiJournalEntryDto>("/api/v1/journal-entries", {
    date,
    reference,
    note,
    entity_id: entityId,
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

/** List the user's journal entries, newest first (optional entity filter). */
export function fetchJournalEntries(
  page = 1,
  pageSize = 20,
  entityId: string | null = null,
): Promise<{
  items: JournalEntry[];
  total: number;
  totalPages: number;
}> {
  const params = new URLSearchParams({ page: String(page), page_size: String(pageSize) });
  if (entityId !== null) {
    params.set("entity_id", entityId);
  }
  return apiGet<{
    items: ApiJournalEntryDto[];
    page: number;
    page_size: number;
    total: number;
    total_pages: number;
  }>(`/api/v1/journal-entries?${params}`).then((dto) => ({
    items: dto.items.map(toJournalEntry),
    total: dto.total,
    totalPages: dto.total_pages,
  }));
}

/** Reverse (extourne) one entry — mirrored lines, two-way links. */
export function reverseJournalEntry(
  entryId: string,
  options: ReversalOptions = {},
): Promise<JournalEntry> {
  return apiPost<ApiJournalEntryDto>(`/api/v1/journal-entries/${entryId}/reverse`, {
    date: options.date ?? null,
    reference: options.reference ?? null,
    note: options.note ?? null,
  }).then(toJournalEntry);
}

/** Generate journal entries from transactions (explicit, idempotent). */
export function generateEntries(input: GenerateEntriesInput): Promise<GenerateEntriesResult> {
  return apiPost<{
    created: number;
    skipped_existing: number;
    skipped_unmapped: number;
    entry_ids: string[];
  }>("/api/v1/accounting/generate-entries", {
    mapping: input.mapping.map((rule) => ({
      category_id: rule.categoryId,
      ledger_account_id: rule.ledgerAccountId,
    })),
    account_mapping: (input.accountMapping ?? []).map((rule) => ({
      account_id: rule.accountId,
      ledger_account_id: rule.ledgerAccountId,
    })),
    date_from: input.dateFrom ?? null,
    date_to: input.dateTo ?? null,
  }).then((dto) => ({
    created: dto.created,
    skippedExisting: dto.skipped_existing,
    skippedUnmapped: dto.skipped_unmapped,
    entryIds: dto.entry_ids,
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

/** Balance sheet (bilan) as of a month end (optional entity filter). */
export function fetchBalanceSheet(
  month: string,
  entityId: string | null = null,
): Promise<BalanceSheet> {
  const params = new URLSearchParams({ month });
  if (entityId !== null) {
    params.set("entity_id", entityId);
  }
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/balance-sheet?${params}`).then(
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

/** Income statement (compte de résultat) for one year (optional entity). */
export function fetchIncomeStatement(
  year: number,
  entityId: string | null = null,
): Promise<IncomeStatement> {
  const params = new URLSearchParams({ year: String(year) });
  if (entityId !== null) {
    params.set("entity_id", entityId);
  }
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/income-statement?${params}`).then(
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

/** Annual VAT summary with the quarterly grid (optional entity filter). */
export function fetchVatSummary(year: number, entityId: string | null = null): Promise<VatSummary> {
  const params = new URLSearchParams({ year: String(year) });
  if (entityId !== null) {
    params.set("entity_id", entityId);
  }
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/vat?${params}`).then((dto) => {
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

/** Download one of the accounting Excel exports (raw bytes). */
export async function downloadAccountingXlsx(
  kind: "bilan" | "resultat" | "tva" | "balance",
  year: number,
  month?: string,
  entityId: string | null = null,
): Promise<{ bytes: ArrayBuffer; filename: string }> {
  const params = new URLSearchParams();
  if (kind === "bilan" || kind === "balance") {
    params.set("month", month ?? `${year}-12`);
  } else {
    params.set("year", String(year));
  }
  if (entityId !== null) {
    params.set("entity_id", entityId);
  }
  const path =
    kind === "bilan"
      ? `/api/v1/accounting/balance-sheet.xlsx?${params}`
      : kind === "balance"
        ? `/api/v1/accounting/trial-balance.xlsx?${params}`
        : kind === "resultat"
          ? `/api/v1/accounting/income-statement.xlsx?${params}`
          : `/api/v1/accounting/vat.xlsx?${params}`;
  const bytes = await apiGetBinary(path);
  const label = kind === "bilan" || kind === "balance" ? (month ?? `${year}-12`) : String(year);
  return { bytes, filename: `${kind}-${label}.xlsx` };
}

/** Download one of the three statement PDFs (raw bytes). */
export async function downloadAccountingPdf(
  kind: "bilan" | "resultat" | "tva",
  year: number,
  month?: string,
  entityId: string | null = null,
): Promise<{ bytes: ArrayBuffer; filename: string }> {
  const params = new URLSearchParams();
  if (kind === "bilan") {
    params.set("month", month ?? `${year}-12`);
  } else {
    params.set("year", String(year));
  }
  if (entityId !== null) {
    params.set("entity_id", entityId);
  }
  const path =
    kind === "bilan"
      ? `/api/v1/accounting/balance-sheet.pdf?${params}`
      : kind === "resultat"
        ? `/api/v1/accounting/income-statement.pdf?${params}`
        : `/api/v1/accounting/vat.pdf?${params}`;
  const bytes = await apiGetBinary(path);
  const label = kind === "bilan" ? (month ?? `${year}-12`) : String(year);
  return { bytes, filename: `${kind}-${label}.pdf` };
}

/** Trial balance (balance des comptes) as of a month end. */
export function fetchTrialBalance(
  month: string,
  entityId: string | null = null,
): Promise<TrialBalance> {
  const params = new URLSearchParams({ month });
  if (entityId !== null) {
    params.set("entity_id", entityId);
  }
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/trial-balance?${params}`).then(
    (dto) => {
      const raw = dto as {
        month: string;
        month_title: string;
        currency: string;
        period: { date_from: string; date_to: string };
        items: {
          code: string;
          name: string;
          type: TrialBalance["items"][number]["type"];
          debit: string;
          credit: string;
          balance: string;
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

/** Cash-flow over the last N complete months + forecast (optional entity). */
export function fetchCashFlow(months = 6, entityId: string | null = null): Promise<CashFlowReport> {
  const params = new URLSearchParams({ months: String(months) });
  if (entityId !== null) {
    params.set("entity_id", entityId);
  }
  return apiGet<Record<string, unknown>>(`/api/v1/accounting/cash-flow?${params}`).then((dto) => {
    const raw = dto as {
      months: number;
      currency: string;
      method: string;
      cash_accounts: string[];
      period: { date_from: string; date_to: string };
      opening_balance: string;
      monthly: {
        month: string;
        month_title: string;
        inflow: string;
        outflow: string;
        net: string;
      }[];
      closing_balance: string;
      forecast: { month: string; amount: string };
    };
    return {
      months: raw.months,
      currency: raw.currency,
      method: raw.method,
      cashAccounts: raw.cash_accounts,
      period: { dateFrom: raw.period.date_from, dateTo: raw.period.date_to },
      openingBalance: raw.opening_balance,
      monthly: raw.monthly.map((line) => ({
        month: line.month,
        monthTitle: line.month_title,
        inflow: line.inflow,
        outflow: line.outflow,
        net: line.net,
      })),
      closingBalance: raw.closing_balance,
      forecast: { ...raw.forecast },
    };
  });
}
