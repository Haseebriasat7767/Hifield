const UUID = /^(?:[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$/i;

export function validateJobWakeup(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  return value.schema_version === 1
    && value.type === "job.wakeup"
    && UUID.test(value.job_id || "")
    && UUID.test(value.owner_id || "")
    && UUID.test(value.project_id || "")
    && typeof value.created_at === "string"
    && Number.isFinite(Date.parse(value.created_at));
}

export async function consumeJobWakeups(batch, env, fetchImpl = fetch) {
  const dispatchUrl = env.HIFIELD_JOB_DISPATCH_URL;
  const secret = env.HIFIELD_WORKER_SECRET;
  if (!dispatchUrl || !secret) {
    for (const message of batch.messages) message.retry({ delaySeconds: 60 });
    console.error("Queue consumer is not configured: HIFIELD_JOB_DISPATCH_URL and HIFIELD_WORKER_SECRET are required.");
    return;
  }

  let parsedUrl;
  try {
    parsedUrl = new URL(dispatchUrl);
  } catch {
    for (const message of batch.messages) message.retry({ delaySeconds: 300 });
    console.error("Queue consumer dispatch URL is invalid.");
    return;
  }
  if (parsedUrl.protocol !== "https:") {
    for (const message of batch.messages) message.retry({ delaySeconds: 300 });
    console.error("Queue consumer requires an HTTPS dispatch URL.");
    return;
  }

  for (const message of batch.messages) {
    if (!validateJobWakeup(message.body)) {
      console.warn("Discarding malformed Hifield queue message.", { messageId: message.id });
      message.ack();
      continue;
    }
    try {
      const response = await fetchImpl(dispatchUrl, {
        method: "POST",
        headers: {
          "Authorization": "Bearer " + secret,
          "Content-Type": "application/json",
          "Idempotency-Key": message.body.job_id,
        },
        body: JSON.stringify(message.body),
        signal: AbortSignal.timeout(8000),
      });
      if (response.ok) {
        message.ack();
      } else if (response.status >= 400 && response.status < 500 && response.status !== 408 && response.status !== 429) {
        console.error("Permanent queue dispatch rejection.", { status: response.status, messageId: message.id });
        message.ack();
      } else {
        message.retry({ delaySeconds: response.status === 429 ? 60 : 15 });
      }
    } catch (error) {
      console.error("Transient queue dispatch failure.", { messageId: message.id, error: String(error).slice(0, 200) });
      message.retry({ delaySeconds: 15 });
    }
  }
}
