/** Outbox tests: queueing, batching and push-response reconciliation. */
import type { ApiSyncPushResponseDto } from "../api/types";
import { pushOutbox } from "../api/sync";
import { MemoryOutboxStorage, MAX_ATTEMPTS, Outbox } from "../offline/outbox";
import { flushOutbox } from "../offline/syncWorker";

jest.mock("../api/sync", () => ({
  pushOutbox: jest.fn(),
}));

const mockedPush = jest.mocked(pushOutbox);

function response(results: { client_id: string; status: string }[]): ApiSyncPushResponseDto {
  return {
    applied: results.filter((r) => r.status === "applied").length,
    duplicates: results.filter((r) => r.status === "duplicate").length,
    noop: results.filter((r) => r.status === "noop").length,
    failed: results.filter((r) => r.status === "error").length,
    results: results.map((r) => ({
      client_id: r.client_id,
      op: "create",
      status: r.status as "applied",
    })),
  };
}

describe("Outbox", () => {
  it("queues mutations oldest-first and reports the size", async () => {
    const outbox = new Outbox(new MemoryOutboxStorage());
    await outbox.enqueue("create", { amount: "1.000" }, null, "c1");
    await outbox.enqueue("delete", null, "tx-123", "c2");

    expect(await outbox.size()).toBe(2);
    const batch = await outbox.nextBatch();
    expect(batch.map((entry) => entry.clientId)).toEqual(["c1", "c2"]);
    expect(batch[1].transactionId).toBe("tx-123");
  });

  it("resolves applied / duplicate / noop entries for good", async () => {
    const outbox = new Outbox(new MemoryOutboxStorage());
    await outbox.enqueue("create", { amount: "1.000" }, null, "c1");
    await outbox.enqueue("create", { amount: "2.000" }, null, "c2");
    await outbox.enqueue("delete", null, "tx", "c3");

    const dropped = await outbox.reconcile(
      response([
        { client_id: "c1", status: "applied" },
        { client_id: "c2", status: "duplicate" },
        { client_id: "c3", status: "noop" },
      ]),
    );
    expect(dropped).toEqual([]);
    expect(await outbox.size()).toBe(0);
  });

  it("retries error entries and drops them after MAX_ATTEMPTS", async () => {
    const outbox = new Outbox(new MemoryOutboxStorage());
    await outbox.enqueue("create", { amount: "1.000" }, null, "c1");

    let dropped: string[] = [];
    for (let attempt = 1; attempt <= MAX_ATTEMPTS; attempt += 1) {
      dropped = await outbox.reconcile(response([{ client_id: "c1", status: "error" }]));
    }
    // Still queued until the very last attempt flips it to dropped.
    expect(await outbox.size()).toBe(0);
    expect(dropped).toEqual(["c1"]);
  });

  it("keeps entries absent from the response (partial batch)", async () => {
    const outbox = new Outbox(new MemoryOutboxStorage());
    await outbox.enqueue("create", { amount: "1.000" }, null, "c1");
    await outbox.enqueue("create", { amount: "2.000" }, null, "c2");

    await outbox.reconcile(response([{ client_id: "c1", status: "applied" }]));
    const remaining = await outbox.nextBatch();
    expect(remaining.map((entry) => entry.clientId)).toEqual(["c2"]);
  });

  it("persists through storage (restarts survive)", async () => {
    const storage = new MemoryOutboxStorage();
    const first = new Outbox(storage);
    await first.enqueue("create", { amount: "1.000" }, null, "c1");

    const second = new Outbox(storage);
    expect(await second.size()).toBe(1);
  });
});

describe("flushOutbox", () => {
  it("is a no-op on an empty queue", async () => {
    const outbox = new Outbox(new MemoryOutboxStorage());
    const outcome = await flushOutbox(outbox);
    expect(outcome.pushed).toBe(false);
    expect(mockedPush).not.toHaveBeenCalled();
  });

  it("pushes one batch and reconciles it", async () => {
    mockedPush.mockResolvedValueOnce(
      response([
        { client_id: "c1", status: "applied" },
        { client_id: "c2", status: "error" },
      ]),
    );
    const outbox = new Outbox(new MemoryOutboxStorage());
    await outbox.enqueue("create", { amount: "1.000" }, null, "c1");
    await outbox.enqueue("create", { amount: "2.000" }, null, "c2");

    const outcome = await flushOutbox(outbox);
    expect(outcome).toMatchObject({ pushed: true, applied: 1, failed: 1 });
    expect(await outbox.size()).toBe(1); // the erroring entry stays queued
  });
});
