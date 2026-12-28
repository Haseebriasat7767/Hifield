import { validateJobWakeup } from "./queue-consumer.js";

function equalSecret(left, right) {
  if (typeof left !== "string" || typeof right !== "string" || !left || !right) return false;
  let mismatch = left.length ^ right.length;
  const length = Math.max(left.length, right.length);
  for (let i = 0; i < length; i++) {
    mismatch |= (left.charCodeAt(i % left.length) || 0) ^ (right.charCodeAt(i % right.length) || 0);
  }
  return mismatch === 0;
}

export async function publishJobWakeup(request, env) {
  const expected = env.HIFIELD_QUEUE_PRODUCER_SECRET;
  const supplied = (request.headers.get("Authorization") || "").replace(/^Bearer\s+/i, "");
  if (!equalSecret(supplied, expected)) {
    return { status: 403, body: { error: "Queue producer authentication failed." } };
  }
  if (!env.HIFIELD_JOBS || typeof env.HIFIELD_JOBS.send !== "function") {
    return { status: 503, body: { error: "Hifield queue producer binding is unavailable." } };
  }
  let body;
  try {
    body = await request.json();
  } catch {
    return { status: 400, body: { error: "Invalid JSON queue wakeup." } };
  }
  if (!validateJobWakeup(body)) {
    return { status: 422, body: { error: "Queue wakeup schema is invalid." } };
  }
  try {
    await env.HIFIELD_JOBS.send(body, { contentType: "json" });
    return { status: 202, body: { accepted: true, job_id: body.job_id } };
  } catch {
    return { status: 503, body: { error: "Queue publish failed; retry the persisted job notification." } };
  }
}
