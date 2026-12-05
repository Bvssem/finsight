/**
 * SQLite-backed outbox storage (production path, Sprint 8).
 *
 * A single `outbox` table keeps the queue across app restarts; rows are
 * rewritten wholesale on every flush (`save` = replace), which is simple,
 * transactional and bounded (the queue holds at most MAX_BATCH * a few
 * batches of pending mutations).
 */

import * as SQLite from "expo-sqlite";
import type { OutboxEntry, SyncOp } from "../api/types";
import type { OutboxStorage } from "./outbox";

interface OutboxRow {
  client_id: string;
  op: SyncOp;
  transaction_id: string | null;
  data: string | null;
  queued_at: string;
  attempts: number | null;
}

/** Opens (or creates) the dedicated outbox database. */
async function openDb(): Promise<SQLite.SQLiteDatabase> {
  return SQLite.openDatabaseSync("finsight-outbox.db");
}

/** Storage adapter persisting the queue in expo-sqlite. */
export class SqliteOutboxStorage implements OutboxStorage {
  async load(): Promise<OutboxEntry[]> {
    const db = await openDb();
    try {
      await ensureTable(db);
      const rows = db.getAllSync<OutboxRow>(
        "SELECT client_id, op, transaction_id, data, queued_at, attempts FROM outbox ORDER BY rowid ASC",
      );
      return rows.map((row) => ({
        clientId: row.client_id,
        op: row.op,
        transactionId: row.transaction_id,
        data: row.data === null ? null : (JSON.parse(row.data) as Record<string, unknown>),
        queuedAt: row.queued_at,
        ...(row.attempts !== null ? { attempts: row.attempts } : {}),
      }));
    } finally {
      db.closeSync();
    }
  }

  async save(entries: OutboxEntry[]): Promise<void> {
    const db = await openDb();
    try {
      await ensureTable(db);
      db.withTransactionSync(() => {
        db.runSync("DELETE FROM outbox");
        for (const entry of entries) {
          db.runSync(
            "INSERT INTO outbox (client_id, op, transaction_id, data, queued_at, attempts) VALUES (?, ?, ?, ?, ?, ?)",
            [
              entry.clientId,
              entry.op,
              entry.transactionId,
              entry.data === null ? null : JSON.stringify(entry.data),
              entry.queuedAt,
              entry.attempts ?? null,
            ],
          );
        }
      });
    } finally {
      db.closeSync();
    }
  }
}

async function ensureTable(db: SQLite.SQLiteDatabase): Promise<void> {
  db.execSync(`
    CREATE TABLE IF NOT EXISTS outbox (
      client_id TEXT PRIMARY KEY NOT NULL,
      op TEXT NOT NULL,
      transaction_id TEXT,
      data TEXT,
      queued_at TEXT NOT NULL,
      attempts INTEGER
    );
  `);
}

/** The shared singleton (in-memory storage until the first access). */
let shared: OutboxStorage | null = null;

/** The process-wide outbox storage (SQLite in production). */
export function getOutboxStorage(): OutboxStorage {
  if (shared === null) {
    shared = new SqliteOutboxStorage();
  }
  return shared;
}
