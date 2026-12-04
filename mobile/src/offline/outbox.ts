/**
 * Offline outbox: a durable queue of transaction mutations (Sprint 8).
 *
 * Design:
 * - Every queued mutation carries a stable `clientId`. The server stores
 *   it on created transactions, so replaying the queue after a crash or a
 *   flaky network reports `duplicate` instead of applying the mutation
 *   twice.
 * - `reconcile` interprets a push response: entries whose result is
 *   `applied`, `duplicate` or `noop` leave the queue for good; `error`
 *   entries are retried up to `MAX_ATTEMPTS` times, then dropped (the UI
 *   surfaces the backend error code before that happens).
 *
 * The queue is storage-agnostic: production persists it in SQLite (see
 * `sqliteOutboxStorage`), tests use `MemoryOutboxStorage`.
 */

import type { ApiSyncPushResponseDto, OutboxEntry, SyncOp } from "../api/types";

/** Attempts before an erroring entry is dropped for good. */
export const MAX_ATTEMPTS = 5;

/** Batch size cap (matches the backend SYNC_MAX_ITEMS). */
export const MAX_BATCH = 100;

export interface OutboxStorage {
  /** Loads every queued entry, oldest first. */
  load(): Promise<OutboxEntry[]>;
  /** Persists the full queue state (replace semantics). */
  save(entries: OutboxEntry[]): Promise<void>;
}

/** In-memory storage (tests, and the fallback when SQLite is unavailable). */
export class MemoryOutboxStorage implements OutboxStorage {
  private entries: OutboxEntry[] = [];

  async load(): Promise<OutboxEntry[]> {
    return [...this.entries];
  }

  async save(entries: OutboxEntry[]): Promise<void> {
    this.entries = [...entries];
  }
}

export class Outbox {
  private storage: OutboxStorage;
  private cached: OutboxEntry[] | null = null;

  constructor(storage: OutboxStorage) {
    this.storage = storage;
  }

  /** Number of queued mutations (for the settings badge). */
  async size(): Promise<number> {
    return (await this.entries()).length;
  }

  /** Queues one mutation; returns its client id. */
  async enqueue(
    op: SyncOp,
    data: Record<string, unknown> | null,
    transactionId: string | null = null,
    clientId: string = defaultClientId(),
  ): Promise<string> {
    const entries = await this.entries();
    entries.push({
      clientId,
      op,
      transactionId,
      data,
      queuedAt: new Date().toISOString(),
    });
    await this.persist(entries);
    return clientId;
  }

  /** The next batch to push (oldest first, capped). */
  async nextBatch(): Promise<OutboxEntry[]> {
    return (await this.entries()).slice(0, MAX_BATCH);
  }

  /**
   * Applies a push response to the queue.
   * Returns the client ids dropped because they errored too many times.
   */
  async reconcile(response: ApiSyncPushResponseDto): Promise<string[]> {
    const entries = await this.entries();
    const byClientId = new Map(entries.map((entry) => [entry.clientId, entry]));
    const dropped: string[] = [];

    for (const result of response.results) {
      const entry = byClientId.get(result.client_id);
      if (entry === undefined) continue;
      byClientId.delete(result.client_id);

      if (result.status === "error") {
        const attempts = (entry.attempts ?? 0) + 1;
        if (attempts >= MAX_ATTEMPTS) {
          dropped.push(entry.clientId);
        } else {
          byClientId.set(entry.clientId, { ...entry, attempts });
        }
      }
      // applied / duplicate / noop: permanently resolved.
    }

    // Keep the original order; entries still in the map keep their LATEST
    // state (error retries carry the incremented `attempts` counter).
    const remaining = entries
      .map((entry) => byClientId.get(entry.clientId))
      .filter((entry): entry is OutboxEntry => entry !== undefined);
    await this.persist(remaining);
    return dropped;
  }

  private async entries(): Promise<OutboxEntry[]> {
    if (this.cached === null) {
      this.cached = await this.storage.load();
    }
    return this.cached;
  }

  private async persist(entries: OutboxEntry[]): Promise<void> {
    this.cached = entries;
    await this.storage.save(entries);
  }
}

function defaultClientId(): string {
  return `outbox-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}
