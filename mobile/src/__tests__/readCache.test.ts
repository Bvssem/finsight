/**
 * Phase 5 read-cache tests: write-through on success, stale fallback only
 * when the server is unreachable, server errors rethrown, session-end
 * clearing and the key-count bound. Runs against the in-memory expo-sqlite
 * mock from jest.setup.ts (the storage layer itself is exercised for real).
 */
import { ApiRequestError } from "../api/client";
import { clearReadCache, readThrough } from "../offline/readCache";

// eslint-disable-next-line @typescript-eslint/no-require-imports
const sqlite = require("expo-sqlite") as {
  __resetReadCache: () => void;
  __readCacheSize: () => number;
};

beforeEach(() => {
  sqlite.__resetReadCache();
});

/** The client's "never reached the server" error (status 0). */
function networkError(): ApiRequestError {
  return new ApiRequestError(0, "network_error", "Cannot reach the server.");
}

describe("readThrough", () => {
  it("serves from the network and writes the payload to the cache", async () => {
    const first = await readThrough("k1", async () => ({ value: 42 }));
    expect(first.source).toBe("network");
    expect(first.data).toEqual({ value: 42 });

    const second = await readThrough("k1", async () => ({ value: 99 }));
    expect(second.source).toBe("network");
    expect(second.data).toEqual({ value: 99 });
    expect(sqlite.__readCacheSize()).toBe(1);
  });

  it("falls back to the cached payload when the server is unreachable", async () => {
    await readThrough("k2", async () => ({ items: ["a"] }));

    const offline = await readThrough("k2", () => Promise.reject(networkError()));

    expect(offline.source).toBe("cache");
    expect(offline.data).toEqual({ items: ["a"] });
    expect(offline.fetchedAt).toBeGreaterThan(0);
  });

  it("rethrows when offline and nothing is cached for the key", async () => {
    await expect(
      readThrough("never-written", () => Promise.reject(networkError())),
    ).rejects.toMatchObject({ status: 0, code: "network_error" });
  });

  it("rethrows server errors instead of masking them with stale data", async () => {
    await readThrough("k3", async () => ({ ok: true }));
    const serverError = new ApiRequestError(500, "internal_error", "boom");

    await expect(readThrough("k3", () => Promise.reject(serverError))).rejects.toBe(serverError);
  });
});

describe("clearReadCache", () => {
  it("empties the cache — the shared-device privacy boundary", async () => {
    await readThrough("k4", async () => ({ a: 1 }));
    expect(sqlite.__readCacheSize()).toBe(1);

    await clearReadCache();

    expect(sqlite.__readCacheSize()).toBe(0);
    await expect(readThrough("k4", () => Promise.reject(networkError()))).rejects.toMatchObject({
      status: 0,
    });
  });
});

describe("cache bounds", () => {
  it("keeps at most 200 keys, evicting the oldest first", async () => {
    for (let index = 0; index < 202; index += 1) {
      await readThrough(`cap:${index}`, async () => ({ index }));
    }

    expect(sqlite.__readCacheSize()).toBe(200);

    await expect(readThrough("cap:0", () => Promise.reject(networkError()))).rejects.toMatchObject({
      status: 0,
    });
    const newest = await readThrough("cap:201", () => Promise.reject(networkError()));
    expect(newest.source).toBe("cache");
    expect(newest.data).toEqual({ index: 201 });
  });
});
