import test from "node:test";
import assert from "node:assert/strict";
import { consumeJobWakeups, validateJobWakeup } from "./queue-consumer.js";

const valid = {
  schema_version: 1,
  type: "job.wakeup",
  job_id: "123e4567-e89b-42d3-a456-426614174000",
  owner_id: "123e4567-e89b-42d3-a456-426614174001",
  project_id: "123e4567-e89b-42d3-a456-426614174002",
  created_at: "2026-12-29T00:00:00.000Z",
};

function message(body) {
  return { id: "msg-1", body, acked: false, retries: [], ack() { this.acked = true; }, retry(options) { this.retries.push(options); } };
}

test("accepts only versioned UUID job wakeups", () => {
  assert.equal(validateJobWakeup(valid), true);
  assert.equal(validateJobWakeup({ ...valid, owner_id: "not-a-uuid" }), false);
  assert.equal(validateJobWakeup({ ...valid, schema_version: 2 }), false);
  assert.equal(validateJobWakeup(null), false);
});

test("retries messages when secure dispatch is not configured", async () => {
  const m = message(valid);
  await consumeJobWakeups({ messages: [m] }, {});
  assert.deepEqual(m.retries, [{ delaySeconds: 60 }]);
  assert.equal(m.acked, false);
});

test("requires HTTPS dispatch endpoint", async () => {
  const m = message(valid);
  await consumeJobWakeups({ messages: [m] }, { HIFIELD_JOB_DISPATCH_URL: "http://example.com", HIFIELD_WORKER_SECRET: "secret" });
  assert.equal(m.retries[0].delaySeconds, 300);
});

test("forwards opaque job metadata with auth and idempotency key", async () => {
  const m = message(valid);
  let request;
  await consumeJobWakeups({ messages: [m] }, {
    HIFIELD_JOB_DISPATCH_URL: "https://engine.example.com/api/v1/platform/workers/queue-dispatch",
    HIFIELD_WORKER_SECRET: "test-secret",
  }, async (url, options) => {
    request = { url, options };
    return new Response("ok", { status: 202 });
  });
  assert.equal(m.acked, true);
  assert.equal(request.options.headers.Authorization, "Bearer test-secret");
  assert.equal(request.options.headers["Idempotency-Key"], valid.job_id);
  assert.equal(JSON.parse(request.options.body).job_id, valid.job_id);
});

test("retries transient dispatch errors and acknowledges permanent client errors", async () => {
  const transient = message(valid);
  await consumeJobWakeups({ messages: [transient] }, {
    HIFIELD_JOB_DISPATCH_URL: "https://engine.example.com/dispatch",
    HIFIELD_WORKER_SECRET: "secret",
  }, async () => new Response("busy", { status: 503 }));
  assert.deepEqual(transient.retries, [{ delaySeconds: 15 }]);

  const permanent = message(valid);
  await consumeJobWakeups({ messages: [permanent] }, {
    HIFIELD_JOB_DISPATCH_URL: "https://engine.example.com/dispatch",
    HIFIELD_WORKER_SECRET: "secret",
  }, async () => new Response("invalid", { status: 422 }));
  assert.equal(permanent.acked, true);
});

test("acknowledges malformed messages without forwarding", async () => {
  const m = message({ ...valid, job_id: "../../other-tenant" });
  let called = false;
  await consumeJobWakeups({ messages: [m] }, {
    HIFIELD_JOB_DISPATCH_URL: "https://engine.example.com/dispatch",
    HIFIELD_WORKER_SECRET: "secret",
  }, async () => { called = true; return new Response("ok"); });
  assert.equal(m.acked, true);
  assert.equal(called, false);
});
