import test from "node:test";
import assert from "node:assert/strict";
import { publishJobWakeup } from "./queue-producer.js";

const wakeup = {
  schema_version: 1,
  type: "job.wakeup",
  job_id: "0123456789abcdef0123456789abcdef",
  owner_id: "1123456789abcdef0123456789abcdef",
  project_id: "2123456789abcdef0123456789abcdef",
  created_at: "2026-12-29T00:00:00.000Z",
};
function request(body, secret = "test-secret") {
  return new Request("https://worker.example/internal/queue/wakeup", {
    method: "POST",
    headers: { Authorization: "Bearer " + secret, "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

test("rejects missing or incorrect producer secret", async () => {
  const result = await publishJobWakeup(request(wakeup, "wrong"), {
    HIFIELD_QUEUE_PRODUCER_SECRET: "test-secret",
    HIFIELD_JOBS: { send: async () => {} },
  });
  assert.equal(result.status, 403);
});

test("rejects malformed wakeup before publishing", async () => {
  let sent = false;
  const result = await publishJobWakeup(request({ ...wakeup, project_id: "not-a-uuid" }), {
    HIFIELD_QUEUE_PRODUCER_SECRET: "test-secret",
    HIFIELD_JOBS: { send: async () => { sent = true; } },
  });
  assert.equal(result.status, 422);
  assert.equal(sent, false);
});

test("publishes only opaque job metadata to the queue", async () => {
  let sent;
  const result = await publishJobWakeup(request(wakeup), {
    HIFIELD_QUEUE_PRODUCER_SECRET: "test-secret",
    HIFIELD_JOBS: { send: async (body, options) => { sent = { body, options }; } },
  });
  assert.equal(result.status, 202);
  assert.deepEqual(sent, { body: wakeup, options: { contentType: "json" } });
});

test("reports queue publish failure as retryable service unavailable", async () => {
  const result = await publishJobWakeup(request(wakeup), {
    HIFIELD_QUEUE_PRODUCER_SECRET: "test-secret",
    HIFIELD_JOBS: { send: async () => { throw new Error("queue offline"); } },
  });
  assert.equal(result.status, 503);
});
