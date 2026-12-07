/**
 * Offline read cache (Phase 5): stale-while-offline for GET queries.
 *
 * The Sprint 8 outbox already queues mutations offline; this module covers
 * the read path. `readThrough` is network-first: a successful fetch writes
 * the payload to a dedicated SQLite database, and only when the request
 * never reaches the server (`ApiRequestError` with status 0, the client's
 * `network_error`) does it fall back to the last cached payload. Server
 * responses (4xx/5xx) are rethrown as-is — the server is reachable and its
 * error must not be masked by stale data.
 *
 * The cache is best-effort: every storage operation is wrapped so a broken
 * database degrades to network-only behaviour instead of breaking queries.
 * Bounds: entries older than 30 days are purged and at most 200 keys are
 * kept (oldest evicted). `clearReadCache` is called from the auth store on
 * every session end (logout, logout-all-devices, expiry) so one device
 * user never reads another user's cached financial data.
 */

import * as SQLite from "expo-sqlite";
import { ApiRequestError } from "../api/client";

/** Result of one read-through call. */
export interface ReadThroughResult<T> {
  data: T;
  source: "network" | "cache";
  /** Epoch milliseconds — when the served payload was fetched. */
  fetchedAt: number;
}

interface CacheRow {
  payload: string;
  fetched_at: number;
}

/** Entries older than this are purged on write. */
const MAX_AGE_MS = 30 * 24 * 60 * 60 * 1000;
/** Upper bound on cached keys (oldest evicted on write). */
const MAX_KEYS = 200;

/** Opens (or creates) the dedicated read-cache database. */
function openDb(): SQLite.SQLiteDatabase {
  return SQLite.openDatabaseSync("finsight-cache.db");
}

function ensureTable(db: SQLite.SQLiteDatabase): void {
  db.execSync(`
    CREATE TABLE IF NOT EXISTS read_cache (
      key TEXT PRIMARY KEY NOT NULL,
      payload TEXT NOT NULL,
      fetched_at INTEGER NOT NULL
    );
  `);
}

/** Reads one cached payload, or null when absent / storage unavailable. */
function getCached(key: string): { payload: unknown; fetchedAt: number } | null {
  try {
    const db = openDb();
    try {
      ensureTable(db);
      const rows = db.getAllSync<CacheRow>(
        "SELECT payload, fetched_at FROM read_cache WHERE key = ?",
        [key],
      );
      const row = rows[0];
      if (row === undefined) {
        return null;
      }
      return { payload: JSON.parse(row.payload) as unknown, fetchedAt: row.fetched_at };
    } finally {
      db.closeSync();
    }
  } catch {
    return null;
  }
}

/** Writes one payload and applies the age/count bounds. */
function put(key: string, payload: unknown): void {
  try {
    const db = openDb();
    try {
      ensureTable(db);
      db.withTransactionSync(() => {
        db.runSync(
          "INSERT OR REPLACE INTO read_cache (key, payload, fetched_at) VALUES (?, ?, ?)",
          [key, JSON.stringify(payload), Date.now()],
        );
        db.runSync("DELETE FROM read_cache WHERE fetched_at < ?", [Date.now() - MAX_AGE_MS]);
        db.runSync(
          "DELETE FROM read_cache WHERE key NOT IN (SELECT key FROM read_cache ORDER BY fetched_at DESC, rowid DESC LIMIT ?)",
          [MAX_KEYS],
        );
      });
    } finally {
      db.closeSync();
    }
  } catch {
    // Cache write failures are non-fatal: the network result is still served.
  }
}

/**
 * Network-first read with offline stale-cache fallback.
 *
 * `fetcher` must go through the shared API client so network failures are
 * reported as `ApiRequestError` with status 0.
 */
export async function readThrough<T>(
  key: string,
  fetcher: () => Promise<T>,
): Promise<ReadThroughResult<T>> {
  try {
    const data = await fetcher();
    put(key, data);
    return { data, source: "network", fetchedAt: Date.now() };
  } catch (error) {
    if (!(error instanceof ApiRequestError) || error.status !== 0) {
      throw error;
    }
    const cached = getCached(key);
    if (cached === null) {
      throw error;
    }
    return { data: cached.payload as T, source: "cache", fetchedAt: cached.fetchedAt };
  }
}

/** Wipes every cached payload (session end — privacy boundary). */
export async function clearReadCache(): Promise<void> {
  try {
    const db = openDb();
    try {
      ensureTable(db);
      db.runSync("DELETE FROM read_cache");
    } finally {
      db.closeSync();
    }
  } catch {
    // Best-effort: a missing/broken database holds nothing to leak.
  }
}
