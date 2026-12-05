/**
 * Offline sync worker (Sprint 8).
 *
 * Flushes the outbox through the sync API. Called opportunistically: on
 * app foreground (AppState listener in the root navigator) and after any
 * failed online mutation was diverted to the queue. Errors are swallowed
 * on purpose — a flush failure simply leaves the queue untouched.
 */

import { pushOutbox } from "../api/sync";
import type { OutboxEntry } from "../api/types";
import type { Outbox } from "./outbox";

export interface FlushOutcome {
  pushed: boolean;
  applied: number;
  duplicates: number;
  noop: number;
  failed: number;
  dropped: string[];
}

/** Flushes one batch (up to MAX_BATCH entries); no-op when offline. */
export async function flushOutbox(outbox: Outbox): Promise<FlushOutcome> {
  const batch: OutboxEntry[] = await outbox.nextBatch();
  if (batch.length === 0) {
    return { pushed: false, applied: 0, duplicates: 0, noop: 0, failed: 0, dropped: [] };
  }

  const response = await pushOutbox(batch);
  const dropped = await outbox.reconcile(response);
  return {
    pushed: true,
    applied: response.applied,
    duplicates: response.duplicates,
    noop: response.noop,
    failed: response.failed,
    dropped,
  };
}
