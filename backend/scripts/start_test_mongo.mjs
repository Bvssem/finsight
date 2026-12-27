// Starts a disposable MongoDB instance for local backend tests.
// CI uses a GitHub Actions MongoDB service container instead.
//
// Usage:
//   MONGOMS_DOWNLOAD_DIR=../../.cache/mongodb-binaries node scripts/start_test_mongo.mjs &
//   .venv/bin/pytest
//
// The binary download (~70 MB) happens once and is cached in MONGOMS_DOWNLOAD_DIR.
import { MongoMemoryServer } from "mongodb-memory-server";

const port = Number(process.env.TEST_MONGO_PORT ?? 27017);
const uriHost = process.env.TEST_MONGO_HOST ?? "127.0.0.1";

// Cap WiredTiger's cache. The default (50 % of RAM − 1 GB) lets a full test
// run balloon mongod's RSS past small dev containers' memory limit, where the
// OOM killer then reaps it mid-suite (pymongo surfaces AutoReconnect and the
// remaining tests error out). The test data is tiny — 256 MiB is plenty.
// CI is unaffected (GitHub Actions uses a MongoDB service container).
const MONGOD_ARGS = ["--wiredTigerCacheSizeGB", "0.25"];

const mongod = await MongoMemoryServer.create({
  instance: { port, ip: uriHost, args: MONGOD_ARGS },
});

console.log(`test-mongo ready on ${mongod.getUri()}`);

const shutdown = async () => {
  await mongod.stop();
  process.exit(0);
};
process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);

// Keep the process alive.
setInterval(() => {}, 1 << 30);
