/**
 * Offline synchronization API calls (Sprint 8).
 *
 * The outbox queue (see `src/offline/outbox.ts`) collects mutations while
 * offline; `pushOutbox` flushes it in one batch and `pullTransactions`
 * walks the server history by `updated_at` cursor for delta syncs.
 */
import { apiGet, apiPost } from "./client";
import type {
  ApiSyncPushItemDto,
  ApiSyncPushResponseDto,
  OutboxEntry,
  SyncPullPage,
} from "./types";

/** Pushes queued mutations; per-item results tell the caller what to drop. */
export function pushOutbox(entries: OutboxEntry[]): Promise<ApiSyncPushResponseDto> {
  const items: ApiSyncPushItemDto[] = entries.map((entry) => ({
    op: entry.op,
    client_id: entry.clientId,
    ...(entry.transactionId !== null ? { transaction_id: entry.transactionId } : {}),
    ...(entry.data !== null ? { data: entry.data } : {}),
  }));
  return apiPost<ApiSyncPushResponseDto>("/api/v1/sync/push", { items });
}

/** One incremental page of the user's transactions (cursor = server_time). */
export function pullTransactions(options: {
  since?: string;
  page?: number;
  pageSize?: number;
}): Promise<SyncPullPage> {
  const params = new URLSearchParams();
  if (options.since !== undefined) params.set("since", options.since);
  if (options.page !== undefined) params.set("page", String(options.page));
  if (options.pageSize !== undefined) params.set("page_size", String(options.pageSize));

  return apiGet<{
    items: Record<string, unknown>[];
    page: number;
    page_size: number;
    total: number;
    since: string | null;
    server_time: string;
  }>(`/api/v1/sync/pull?${params.toString()}`).then((dto) => ({
    items: dto.items,
    page: dto.page,
    pageSize: dto.page_size,
    total: dto.total,
    since: dto.since,
    serverTime: dto.server_time,
  }));
}
