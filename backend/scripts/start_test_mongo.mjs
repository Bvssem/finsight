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

const mongod = await MongoMemoryServer.create({
  instance: { port, ip: uriHost },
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
