/** Transaction API calls. Amounts cross the wire as 3-decimal TND strings. */
import { apiDelete, apiGet, apiPatch, apiPost } from "./client";
import type {
  ApiTransactionDto,
  ApiTransactionListDto,
  Transaction,
  TransactionList,
  TransactionScope,
  TransactionType,
} from "./types";
import { toTransaction, toTransactionList } from "./types";

export interface TransactionFilters {
  page?: number;
  pageSize?: number;
  type?: TransactionType;
  categoryId?: string;
  accountId?: string;
  dateFrom?: string;
  dateTo?: string;
  /** Task 9: filter by usage scope (undefined = all scopes). */
  scope?: TransactionScope;

  /** true: only geolocated transactions (map screen); false: only unlocated. */
  hasLocation?: boolean;

  /** Substring search over the note (case/accent-insensitive, Task 11). */
  q?: string;
}

export interface TransactionInput {
  type: TransactionType;
  /** TND amount with exactly 3 decimals, dot separator (e.g. "125.500"). */
  amount: string;
  categoryId?: string | null;
  /** Account to link (null/undefined = unassigned). */
  accountId?: string | null;
  note?: string | null;
  /** ISO 8601 date-time, e.g. "2026-12-01T00:00:00Z". */
  date: string;
  /** Optional usage scope (task 9); null/undefined = no scope. */
  scope?: TransactionScope | null;

  /** Optional WGS84 pair (decimal degrees); both null = no location. */
  latitude?: number | null;
  longitude?: number | null;
}

function buildQuery(filters: TransactionFilters): string {
  const params = new URLSearchParams();
  if (filters.page !== undefined) {
    params.set("page", String(filters.page));
  }
  if (filters.pageSize !== undefined) {
    params.set("page_size", String(filters.pageSize));
  }
  if (filters.type !== undefined) {
    params.set("type", filters.type);
  }
  if (filters.categoryId !== undefined && filters.categoryId !== "") {
    params.set("category_id", filters.categoryId);
  }
  if (filters.accountId !== undefined && filters.accountId !== "") {
    params.set("account_id", filters.accountId);
  }
  if (filters.dateFrom !== undefined) {
    params.set("date_from", filters.dateFrom);
  }
  if (filters.dateTo !== undefined) {
    params.set("date_to", filters.dateTo);
  }
  if (filters.scope !== undefined) {
    params.set("scope", filters.scope);
  }
  if (filters.hasLocation !== undefined) {
    params.set("has_location", String(filters.hasLocation));
  }
  if (filters.q !== undefined && filters.q !== "") {
    params.set("q", filters.q);
  }
  const query = params.toString();
  return query === "" ? "" : `?${query}`;
}

export function fetchTransactions(filters: TransactionFilters = {}): Promise<TransactionList> {
  return apiGet<ApiTransactionListDto>(`/api/v1/transactions${buildQuery(filters)}`).then(
    toTransactionList,
  );
}

export function fetchTransaction(id: string): Promise<Transaction> {
  return apiGet<ApiTransactionDto>(`/api/v1/transactions/${id}`).then(toTransaction);
}

export function createTransaction(input: TransactionInput): Promise<Transaction> {
  return apiPost<ApiTransactionDto>("/api/v1/transactions", {
    type: input.type,
    amount: input.amount,
    category_id: input.categoryId ?? null,
    account_id: input.accountId ?? null,
    note: input.note ?? null,
    date: input.date,
    ...(input.scope !== undefined ? { scope: input.scope ?? "" } : {}),

    latitude: input.latitude ?? null,
    longitude: input.longitude ?? null,
  }).then(toTransaction);
}

export function updateTransaction(
  id: string,
  changes: Partial<TransactionInput>,
): Promise<Transaction> {
  return apiPatch<ApiTransactionDto>(`/api/v1/transactions/${id}`, {
    ...(changes.type !== undefined ? { type: changes.type } : {}),
    ...(changes.amount !== undefined ? { amount: changes.amount } : {}),
    ...(changes.categoryId !== undefined ? { category_id: changes.categoryId ?? null } : {}),
    ...(changes.accountId !== undefined ? { account_id: changes.accountId ?? null } : {}),
    ...(changes.note !== undefined ? { note: changes.note } : {}),
    ...(changes.date !== undefined ? { date: changes.date } : {}),
    // "" clears the scope server-side (same convention as category/account).
    ...(changes.scope !== undefined ? { scope: changes.scope ?? "" } : {}),

    // The location pair always moves together: sending both (null = clear)
    // matches the backend's both-or-neither rule.
    ...(changes.latitude !== undefined
      ? { latitude: changes.latitude ?? null, longitude: changes.longitude ?? null }
      : {}),
  }).then(toTransaction);
}

export function deleteTransaction(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/transactions/${id}`);
}
