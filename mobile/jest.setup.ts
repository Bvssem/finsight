/**
 * Global Jest setup: mocks for modules that touch native APIs.
 * Tokens are stored with expo-secure-store — the mock keeps unit tests hermetic.
 */
jest.mock("expo-secure-store", () => ({
  getItemAsync: jest.fn(async (_key: string) => null),
  setItemAsync: jest.fn(async (_key: string, _value: string) => undefined),
  deleteItemAsync: jest.fn(async (_key: string) => undefined),
}));

jest.mock("expo-constants", () => ({
  default: {
    expoConfig: {
      extra: { apiUrl: "http://localhost:8000" },
    },
  },
  expoConfig: {
    extra: { apiUrl: "http://localhost:8000" },
  },
}));

/**
 * In-memory expo-sqlite fake covering exactly the statements issued by
 * `src/offline/readCache.ts` (Phase 5). Screen tests run the real hooks,
 * which read-through this mock; unknown statements throw loudly so an
 * unmocked code path is visible instead of silently passing.
 */
jest.mock("expo-sqlite", () => {
  const rows = new Map<string, { payload: string; fetched_at: number }>();

  function fail(sql: string): never {
    throw new Error(`expo-sqlite mock: unexpected statement: ${sql}`);
  }

  function runSync(sql: string, params: unknown[] = []): { changes: number } {
    const statement = sql.replace(/\s+/g, " ").trim();
    if (statement.startsWith("INSERT OR REPLACE INTO read_cache")) {
      const [key, payload, fetchedAt] = params as [string, string, number];
      rows.set(key, { payload, fetched_at: fetchedAt });
      return { changes: 1 };
    }
    if (statement === "DELETE FROM read_cache") {
      const changes = rows.size;
      rows.clear();
      return { changes };
    }
    if (statement.startsWith("DELETE FROM read_cache WHERE fetched_at <")) {
      const cutoff = params[0] as number;
      let changes = 0;
      for (const [key, row] of rows) {
        if (row.fetched_at < cutoff) {
          rows.delete(key);
          changes += 1;
        }
      }
      return { changes };
    }
    if (
      statement.startsWith(
        "DELETE FROM read_cache WHERE key NOT IN (SELECT key FROM read_cache ORDER BY fetched_at DESC, rowid DESC LIMIT",
      )
    ) {
      const keep = params[0] as number;
      // Mirror the SQL: rank by fetched_at DESC, then insertion order DESC
      // (the mock's stand-in for rowid), so ties evict the oldest inserted.
      const ranked = [...rows.entries()].map(([key, row], index) => ({ key, row, index }));
      ranked.sort((a, b) => b.row.fetched_at - a.row.fetched_at || b.index - a.index);
      let changes = 0;
      for (const { key } of ranked.slice(keep)) {
        rows.delete(key);
        changes += 1;
      }
      return { changes };
    }
    return fail(statement);
  }

  const database = {
    execSync: (sql: string) => {
      const statement = sql.replace(/\s+/g, " ").trim();
      if (
        statement.startsWith("CREATE TABLE IF NOT EXISTS read_cache") ||
        statement.startsWith("CREATE TABLE IF NOT EXISTS outbox")
      ) {
        return;
      }
      fail(statement);
    },
    getAllSync: <T>(sql: string, params: unknown[] = []): T[] => {
      const statement = sql.replace(/\s+/g, " ").trim();
      if (statement === "SELECT payload, fetched_at FROM read_cache WHERE key = ?") {
        const row = rows.get(params[0] as string);
        return (row === undefined ? [] : [row]) as T[];
      }
      return fail(statement) as T[];
    },
    runSync,
    withTransactionSync: (fn: () => void) => fn(),
    closeSync: () => undefined,
  };

  return {
    openDatabaseSync: (_name: string) => database,
    __resetReadCache: () => rows.clear(),
    __readCacheSize: () => rows.size,
  };
});
