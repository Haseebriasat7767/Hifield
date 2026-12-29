import { createClient } from "npm:@supabase/supabase-js@2";

const supabaseUrl = Deno.env.get("SUPABASE_URL") ?? "";
const serviceKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") ?? Deno.env.get("SUPABASE_SECRET_KEY") ?? "";
const supabase = createClient(supabaseUrl, serviceKey, {
  auth: { persistSession: false, autoRefreshToken: false, detectSessionInUrl: false },
});

const allowedOrigins = new Set([
  "https://hifield.pages.dev",
  "http://localhost:5173",
]);
const headersFor = (origin: string | null) => ({
  "Content-Type": "application/json",
  "Access-Control-Allow-Headers": "authorization, apikey, content-type",
  "Access-Control-Allow-Methods": "GET, POST, PUT, PATCH, DELETE, OPTIONS",
  "Access-Control-Allow-Origin": origin && allowedOrigins.has(origin) ? origin : "https://hifield.pages.dev",
  "Vary": "Origin",
});
const reply = (data: unknown, status = 200, origin: string | null = null) =>
  new Response(JSON.stringify(data), { status, headers: headersFor(origin) });
const fail = (status: number, message: string, origin: string | null) =>
  reply({ error: message }, status, origin);

function hex(bytes: Uint8Array): string {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
}
function envEncryptionKey(): Uint8Array {
  const encoded = Deno.env.get("HIFIELD_CLOUD_ENCRYPTION_KEY") ?? "";
  if (!encoded) throw new Error("HIFIELD_CLOUD_ENCRYPTION_KEY is not configured.");
  const normalized = encoded.replace(/-/g, "+").replace(/_/g, "/");
  let raw: string;
  try { raw = atob(normalized + "=".repeat((4 - normalized.length % 4) % 4)); }
  catch { throw new Error("HIFIELD_CLOUD_ENCRYPTION_KEY is invalid."); }
  const bytes = Uint8Array.from(raw, (c) => c.charCodeAt(0));
  if (bytes.length !== 32) throw new Error("HIFIELD_CLOUD_ENCRYPTION_KEY must decode to 32 bytes.");
  return bytes;
}
async function encryptEnvValue(value: string, ownerId: string, serviceId: string, keyName: string): Promise<string> {
  const key = await crypto.subtle.importKey("raw", envEncryptionKey(), { name: "AES-GCM" }, false, ["encrypt"]);
  const nonce = crypto.getRandomValues(new Uint8Array(12));
  const aad = new TextEncoder().encode(`${ownerId}:${serviceId}:${keyName}`);
  const encrypted = await crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce, additionalData: aad }, key, new TextEncoder().encode(value));
  const bytes = new Uint8Array(nonce.length + encrypted.byteLength);
  bytes.set(nonce);
  bytes.set(new Uint8Array(encrypted), nonce.length);
  return "\\x" + hex(bytes);
}
function validRepo(value: unknown): string | null {
  if (value === null || value === undefined || value === "") return null;
  if (typeof value !== "string" || value.length > 500) throw new Error("Repository URL is invalid.");
  const parsed = new URL(value);
  if (parsed.protocol !== "https:" || !["github.com", "www.github.com"].includes(parsed.hostname) ||
      parsed.username || parsed.password || parsed.search || parsed.hash ||
      parsed.pathname.split("/").filter(Boolean).length < 2) {
    throw new Error("Repository must be an HTTPS GitHub URL without credentials.");
  }
  return value.replace(/\/$/, "");
}
async function audit(ownerId: string, action: string, resourceType: string, resourceId: string | null, metadata: Record<string, unknown> = {}) {
  const { error } = await supabase.from("hifield_cloud_audit_events").insert({
    id: crypto.randomUUID().replace(/-/g, ""),
    owner_id: ownerId,
    actor_user_id: ownerId,
    action,
    resource_type: resourceType,
    resource_id: resourceId,
    metadata,
  });
  return !error;
}
async function ownedService(ownerId: string, serviceId: string) {
  const { data, error } = await supabase.from("hifield_cloud_services").select("*")
    .eq("owner_id", ownerId).eq("service_id", serviceId).maybeSingle();
  if (error) throw new Error("Could not read service.");
  if (!data) return null;
  return data;
}

Deno.serve(async (req: Request) => {
  const origin = req.headers.get("origin");
  if (req.method === "OPTIONS") {
    if (origin && !allowedOrigins.has(origin)) return new Response(null, { status: 403 });
    return new Response("ok", { headers: headersFor(origin) });
  }
  if (origin && !allowedOrigins.has(origin)) return fail(403, "Origin not allowed.", origin);
  if (!supabaseUrl || !serviceKey) return fail(503, "Hifield Cloud backend credentials are unavailable.", origin);

  const authHeader = req.headers.get("authorization") ?? "";
  if (!authHeader.startsWith("Bearer ")) return fail(401, "Authentication required.", origin);
  const token = authHeader.slice(7).trim();
  if (!token || token.length > 8192) return fail(401, "Invalid access token.", origin);

  const { data: authData, error: authError } = await supabase.auth.getUser(token);
  const userId = authData?.user?.id;
  if (authError || !userId) return fail(401, "Invalid or expired Supabase access token.", origin);

  const url = new URL(req.url);
  const marker = "/hifield-cloud-api";
  const markerIndex = url.pathname.indexOf(marker);
  const path = markerIndex >= 0 ? url.pathname.slice(markerIndex + marker.length) || "/" : url.pathname;
  const parts = path.split("/").filter(Boolean);
  const ownerId = userId;

  try {
    if (req.method === "GET" && parts.length === 1 && parts[0] === "services") {
      const { data, error } = await supabase.from("hifield_cloud_services").select("*")
        .eq("owner_id", ownerId).order("created_at", { ascending: false }).limit(100);
      if (error) throw error;
      return reply({ services: data ?? [] }, 200, origin);
    }

    if (req.method === "POST" && parts.length === 1 && parts[0] === "services") {
      const body = await req.json();
      const types = ["static_site", "worker", "web_service", "private_service", "background_worker", "cron_job"];
      const runtimes = ["cloudflare_worker", "static_assets", "container"];
      if (typeof body.name !== "string" || !body.name.trim() || body.name.length > 100 ||
          !types.includes(body.service_type) || !runtimes.includes(body.runtime)) {
        return fail(422, "Service name, type or runtime is invalid.", origin);
      }
      if (body.service_type === "static_site" && body.runtime !== "static_assets") return fail(422, "Static sites require the static_assets runtime.", origin);
      if (body.service_type === "worker" && body.runtime !== "cloudflare_worker") return fail(422, "Worker services require the cloudflare_worker runtime.", origin);
      const serviceId = crypto.randomUUID().replace(/-/g, "");
      const payload = {
        service_id: serviceId, owner_id: ownerId, name: body.name.trim(),
        service_type: body.service_type, runtime: body.runtime,
        repository_url: validRepo(body.repository_url),
        repository_branch: typeof body.repository_branch === "string" && body.repository_branch.length <= 120 ? body.repository_branch : "main",
        root_directory: typeof body.root_directory === "string" && body.root_directory.length <= 240 ? body.root_directory : ".",
        build_command: typeof body.build_command === "string" ? body.build_command.slice(0, 500) : null,
        start_command: typeof body.start_command === "string" ? body.start_command.slice(0, 500) : null,
        region: typeof body.region === "string" ? body.region.slice(0, 80) : "auto",
        plan: "free", status: "draft", configuration: {},
      };
      const { data, error } = await supabase.from("hifield_cloud_services").insert(payload).select("*").single();
      if (error) throw error;
      const auditRecorded = await audit(ownerId, "service.created", "service", serviceId);
      return reply({ service: data, audit_recorded: auditRecorded, runtime_state: "not_deployed" }, 201, origin);
    }

    if (parts[0] === "services" && parts.length >= 2) {
      const serviceId = parts[1];
      const service = await ownedService(ownerId, serviceId);
      if (!service) return fail(404, "Service not found.", origin);

      if (req.method === "GET" && parts.length === 2) return reply({ service }, 200, origin);

      if (req.method === "PATCH" && parts.length === 2) {
        const body = await req.json();
        const allowed = ["name", "repository_branch", "root_directory", "build_command", "start_command", "region"];
        const changes: Record<string, unknown> = {};
        for (const key of allowed) if (Object.hasOwn(body, key)) changes[key] = body[key];
        if (Object.keys(changes).length === 0) return fail(422, "No supported settings were supplied.", origin);
        if (typeof changes.name === "string") changes.name = changes.name.trim();
        changes.updated_at = new Date().toISOString();
        const { data, error } = await supabase.from("hifield_cloud_services").update(changes)
          .eq("owner_id", ownerId).eq("service_id", serviceId).select("*").single();
        if (error) throw error;
        const auditRecorded = await audit(ownerId, "service.updated", "service", serviceId, { fields: Object.keys(changes).filter(k => k !== "updated_at") });
        return reply({ service: data, audit_recorded: auditRecorded }, 200, origin);
      }

      if (parts[2] === "deployments" && req.method === "POST" && parts.length === 3) {
        if (!service.repository_url) return fail(409, "Connect a GitHub repository before requesting a deployment.", origin);
        const body = await req.json().catch(() => ({}));
        const deploymentId = crypto.randomUUID().replace(/-/g, "");
        const payload = {
          deployment_id: deploymentId, service_id: serviceId, owner_id: ownerId,
          commit_sha: typeof body.commit_sha === "string" ? body.commit_sha.slice(0, 40) : null,
          commit_message: typeof body.commit_message === "string" ? body.commit_message.slice(0, 500) : null,
          trigger_type: body.trigger_type === "api" ? "api" : "manual", status: "queued", build_log: "",
        };
        const { data, error } = await supabase.from("hifield_cloud_deployments").insert(payload).select("*").single();
        if (error) throw error;
        const { error: updateError } = await supabase.from("hifield_cloud_services").update({
          latest_deployment_id: deploymentId, updated_at: new Date().toISOString(),
        }).eq("owner_id", ownerId).eq("service_id", serviceId);
        if (updateError) throw updateError;
        const auditRecorded = await audit(ownerId, "deployment.requested", "deployment", deploymentId, { status: "queued" });
        return reply({
          deployment: data, audit_recorded: auditRecorded, execution: "queued_only",
          message: "Request recorded. Build runner and runtime adapter are not connected; no customer code has been executed.",
        }, 202, origin);
      }

      if (parts[2] === "deployments" && req.method === "GET" && parts.length === 3) {
        const { data, error } = await supabase.from("hifield_cloud_deployments").select("*")
          .eq("owner_id", ownerId).eq("service_id", serviceId)
          .order("created_at", { ascending: false }).limit(100);
        if (error) throw error;
        return reply({ deployments: data ?? [] }, 200, origin);
      }

      if (parts[2] === "logs" && req.method === "GET" && parts.length === 3) {
        const limit = Math.max(1, Math.min(500, Number(url.searchParams.get("limit") ?? 100) || 100));
        const { data, error } = await supabase.from("hifield_cloud_logs")
          .select("id,service_id,deployment_id,level,source,message,created_at")
          .eq("owner_id", ownerId).eq("service_id", serviceId)
          .order("created_at", { ascending: false }).limit(limit);
        if (error) throw error;
        return reply({ logs: data ?? [] }, 200, origin);
      }

      if (parts[2] === "env" && req.method === "GET" && parts.length === 3) {
        const { data, error } = await supabase.from("hifield_cloud_env_vars")
          .select("id,service_id,key,is_secret,created_at,updated_at")
          .eq("owner_id", ownerId).eq("service_id", serviceId).order("key");
        if (error) throw error;
        return reply({ environment: data ?? [], values_returned: false }, 200, origin);
      }

      if (parts[2] === "env" && req.method === "PUT" && parts.length === 3) {
        const body = await req.json();
        if (typeof body.key !== "string" || !/^[A-Za-z_][A-Za-z0-9_]{0,127}$/.test(body.key) ||
            typeof body.value !== "string" || body.value.length > 16384) {
          return fail(422, "Environment-variable name or value is invalid.", origin);
        }
        let encrypted: string;
        try { encrypted = await encryptEnvValue(body.value, ownerId, serviceId, body.key); }
        catch { return fail(503, "Environment-variable encryption is not configured.", origin); }
        const payload = {
          id: crypto.randomUUID().replace(/-/g, ""), service_id: serviceId, owner_id: ownerId,
          key: body.key, value_ciphertext: encrypted, is_secret: body.is_secret !== false,
        };
        const { data, error } = await supabase.from("hifield_cloud_env_vars")
          .upsert(payload, { onConflict: "service_id,key" })
          .select("id,service_id,key,is_secret,created_at,updated_at").single();
        if (error) throw error;
        const auditRecorded = await audit(ownerId, "environment.updated", "service", serviceId, { key_name: body.key });
        return reply({ environment: data, audit_recorded: auditRecorded, value_returned: false }, 200, origin);
      }

      if (parts[2] === "env" && req.method === "DELETE" && parts.length === 4) {
        const keyName = decodeURIComponent(parts[3]);
        if (!/^[A-Za-z_][A-Za-z0-9_]{0,127}$/.test(keyName)) return fail(422, "Environment-variable name is invalid.", origin);
        const { data, error } = await supabase.from("hifield_cloud_env_vars").delete()
          .eq("owner_id", ownerId).eq("service_id", serviceId).eq("key", keyName).select("id");
        if (error) throw error;
        if (!data?.length) return fail(404, "Environment variable not found.", origin);
        const auditRecorded = await audit(ownerId, "environment.deleted", "service", serviceId, { key_name: keyName });
        return reply({ status: "deleted", audit_recorded: auditRecorded }, 200, origin);
      }
    }

    return fail(404, "Hifield Cloud endpoint not found.", origin);
  } catch (error) {
    console.error("Hifield Cloud API request failed:", error);
    return fail(500, "Hifield Cloud request could not be completed.", origin);
  }
});
