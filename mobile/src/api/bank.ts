/** Bank API calls: provider catalog, account links, sandbox synchronization. */
import { apiDelete, apiGet, apiPost } from "./client";
import type { BankLink, BankProviderInfo, BankSyncResult } from "./types";

interface ApiBankLinkDto {
  id: string;
  provider: string;
  account: { id: string; name: string; type: string; currency: string } | null;
  last_synced_at: string | null;
  created_at: string;
  updated_at: string;
  version: number;
}

function toBankLink(dto: ApiBankLinkDto): BankLink {
  return {
    id: dto.id,
    provider: dto.provider,
    account: dto.account,
    lastSyncedAt: dto.last_synced_at,
    createdAt: dto.created_at,
    updatedAt: dto.updated_at,
    version: dto.version,
  };
}

interface ApiBankSyncResultDto {
  link: ApiBankLinkDto;
  import_record: import("../api/types").ImportItem | null;
  fetched: number;
  imported: number;
  skipped: number;
}

/** The available bank providers (Sprint 5: the deterministic sandbox). */
export function fetchBankProviders(): Promise<BankProviderInfo[]> {
  return apiGet<{ items: BankProviderInfo[] }>("/api/v1/bank/providers").then(
    (dto) => dto.items,
  );
}

/** The user's bank connections with their embedded account. */
export function fetchBankLinks(): Promise<BankLink[]> {
  return apiGet<{ items: ApiBankLinkDto[] }>("/api/v1/bank/links").then((dto) =>
    dto.items.map(toBankLink),
  );
}

/** Link one account to a provider (409 bank_link_exists on duplicates). */
export function linkBankAccount(provider: string, accountId: string): Promise<BankLink> {
  return apiPost<ApiBankLinkDto>("/api/v1/bank/links", {
    provider,
    account_id: accountId,
  }).then(toBankLink);
}

/** Unlink a bank connection (already-imported transactions are kept). */
export function unlinkBankAccount(linkId: string): Promise<void> {
  return apiDelete<void>(`/api/v1/bank/links/${linkId}`);
}

/** Synchronize: new movements become a rollbackable import, duplicates skipped. */
export function syncBankLink(linkId: string): Promise<BankSyncResult> {
  return apiPost<ApiBankSyncResultDto>(`/api/v1/bank/links/${linkId}/sync`).then((dto) => ({
    link: toBankLink(dto.link),
    importRecord: dto.import_record,
    fetched: dto.fetched,
    imported: dto.imported,
    skipped: dto.skipped,
  }));
}
