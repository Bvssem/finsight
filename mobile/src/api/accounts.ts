/** Account API calls. Balances cross the wire as signed 3-decimal TND strings. */
import { apiDelete, apiGet, apiPatch, apiPost } from "./client";
import type { Account, AccountList, AccountType, ApiAccountDto, ApiAccountListDto } from "./types";
import { toAccount, toAccountList } from "./types";

export interface AccountInput {
  name: string;
  type: AccountType;
  /** Entity id or null (no entity). */
  entityId?: string | null;
  /** Signed TND opening balance, 3 decimals, dot separator (e.g. "-50.500"). */
  openingBalance?: string;
}

export interface AccountChanges {
  name?: string;
  type?: AccountType;
  /** null detaches the entity. */
  entityId?: string | null;
  openingBalance?: string;
  archived?: boolean;
}

/** Lists the accounts with their live balances (optionally with archived ones). */
export function fetchAccounts(options: { includeArchived?: boolean } = {}): Promise<AccountList> {
  const suffix = options.includeArchived ? "?include_archived=true" : "";
  return apiGet<ApiAccountListDto>(`/api/v1/accounts${suffix}`).then(toAccountList);
}

/** Fetches one account with its live balance. */
export function fetchAccount(id: string): Promise<Account> {
  return apiGet<ApiAccountDto>(`/api/v1/accounts/${id}`).then(toAccount);
}

/** Creates an account (409 account_name_taken on duplicates). */
export function createAccount(input: AccountInput): Promise<Account> {
  return apiPost<ApiAccountDto>("/api/v1/accounts", {
    name: input.name,
    type: input.type,
    entity_id: input.entityId ?? null,
    ...(input.openingBalance !== undefined && input.openingBalance !== ""
      ? { opening_balance: input.openingBalance }
      : {}),
  }).then(toAccount);
}

/** Updates an account (name, type, entity, opening balance, archived flag). */
export function updateAccount(id: string, changes: AccountChanges): Promise<Account> {
  return apiPatch<ApiAccountDto>(`/api/v1/accounts/${id}`, {
    ...(changes.name !== undefined ? { name: changes.name } : {}),
    ...(changes.type !== undefined ? { type: changes.type } : {}),
    ...(changes.entityId !== undefined ? { entity_id: changes.entityId } : {}),
    ...(changes.openingBalance !== undefined && changes.openingBalance !== ""
      ? { opening_balance: changes.openingBalance }
      : {}),
    ...(changes.archived !== undefined ? { archived: changes.archived } : {}),
  }).then(toAccount);
}

/** Deletes an account (409 account_in_use while transactions reference it). */
export function deleteAccount(id: string): Promise<void> {
  return apiDelete<void>(`/api/v1/accounts/${id}`);
}
