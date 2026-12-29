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

const cloudflareAccountId = "bd916f15dde6dff458279940aff53738";

async function cloudflarePagesApi(method: string, path: string, body?: Record<string, unknown>) {
  const token = Deno.env.get("HIFIELD_CLOUD_CF_API_TOKEN") ?? "";
  if (!token) throw new Error("HIFIELD_CLOUD_CF_API_TOKEN is not configured in Supabase Edge Function secrets.");
  const response = await fetch("https://api.cloudflare.com/client/v4" + path, {
    method,
    headers: { Authorization: "Bearer " + token, "Content-Type": "application/json" },
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || payload.success !== true) {
    const detail = Array.isArray(payload.errors) ? payload.errors.map((item: { message?: string }) => item.message).filter(Boolean).join("; ") : "";
    throw new Error("Cloudflare Pages API request failed (" + response.status + ")" + (detail ? ": " + detail.slice(0, 500) : "."));
  }
  return payload.result;
}


async function cloudflareWorkerUpload(scriptName: string, source: string) {
  const token = Deno.env.get("HIFIELD_CLOUD_CF_WORKERS_API_TOKEN") ?? "";
  if (!token) throw new Error("Add HIFIELD_CLOUD_CF_WORKERS_API_TOKEN to Supabase Edge Function secrets. It needs Account Workers Scripts:Edit permission; the Pages token is not assumed to include it.");
  const metadata = { main_module: "worker.mjs", compatibility_date: "2026-12-29", workers_dev: true, bindings: [] };
  const form = new FormData();
  form.append("metadata", new Blob([JSON.stringify(metadata)], { type: "application/json" }));
  form.append("worker.mjs", new Blob([source], { type: "application/javascript+module" }), "worker.mjs");
  const response = await fetch("https://api.cloudflare.com/client/v4/accounts/" + cloudflareAccountId + "/workers/scripts/" + encodeURIComponent(scriptName), {
    method: "PUT", headers: { Authorization: "Bearer " + token }, body: form,
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok || payload.success !== true) {
    const detail = Array.isArray(payload.errors) ? payload.errors.map((item: { message?: string }) => item.message).filter(Boolean).join("; ") : "";
    throw new Error("Cloudflare Workers API request failed (" + response.status + ")" + (detail ? ": " + detail.slice(0, 400) : "."));
  }
  return payload.result;
}

async function deployCloudflareWorker(service: Record<string, any>, deploymentId: string, ownerId: string) {
  if (!service.repository_url) throw new Error("Connect a public GitHub repository before deploying this Worker.");
  const git = await githubRepositoryDetails(service.repository_url);
  const branch = String(service.repository_branch || git.defaultBranch || "main");
  const entrypoint = String(service.configuration?.worker_entrypoint || "worker.js");
  if (!/^[A-Za-z0-9._/-]{1,180}$/.test(entrypoint) || entrypoint.split("/").some((part) => !part || part === "." || part === "..")) {
    throw new Error("Worker entrypoint must be a safe repository-relative path, such as worker.js.");
  }
  const root = String(service.root_directory || ".").replace(/^\/+|\/+$/g, "");
  const filePath = [root && root !== "." ? root : "", entrypoint].filter(Boolean).join("/");
  const apiUrl = "https://api.github.com/repos/" + encodeURIComponent(git.owner) + "/" + encodeURIComponent(git.repoName) +
    "/contents/" + filePath.split("/").map(encodeURIComponent).join("/") + "?ref=" + encodeURIComponent(branch);
  const sourceResponse = await fetch(apiUrl, { headers: { Accept: "application/vnd.github+json", "User-Agent": "Hifield-Cloud" } });
  if (!sourceResponse.ok) throw new Error(sourceResponse.status === 404 ? "Worker entrypoint not found in the selected public GitHub branch: " + filePath : "GitHub source retrieval failed (" + sourceResponse.status + ").");
  const sourceFile = await sourceResponse.json();
  if (sourceFile.type !== "file" || typeof sourceFile.content !== "string" || sourceFile.encoding !== "base64") throw new Error("Worker entrypoint must be a regular GitHub file.");
  const source = atob(sourceFile.content.replace(/\s/g, ""));
  if (!source || source.length > 1024 * 1024) throw new Error("Worker entrypoint must be between 1 byte and 1 MiB.");
  if (!/\bexport\s+default\b/.test(source) || !/\bfetch\s*\(/.test(source)) {
    throw new Error("This first adapter accepts a single-file ES module with a default fetch handler only; npm dependencies and bundling are not supported yet.");
  }
  const scriptName = "hf-" + String(service.service_id).replace(/[^a-z0-9]/gi, "").slice(0, 24).toLowerCase();
  await cloudflareWorkerUpload(scriptName, source);
  let productionUrl = null;
  try {
    const token = Deno.env.get("HIFIELD_CLOUD_CF_WORKERS_API_TOKEN") ?? "";
    const subResponse = await fetch("https://api.cloudflare.com/client/v4/accounts/" + cloudflareAccountId + "/workers/subdomain", { headers: { Authorization: "Bearer " + token } });
    const subPayload = await subResponse.json().catch(() => ({}));
    const subdomain = subPayload?.result?.subdomain;
    if (subResponse.ok && subPayload.success === true && typeof subdomain === "string" && subdomain) productionUrl = "https://" + scriptName + "." + subdomain + ".workers.dev";
  } catch { /* Workers.dev may not be enabled for this account. */ }
  const configuration = { ...(service.configuration || {}), cloudflare_provider: "workers", cloudflare_worker_script: scriptName, worker_entrypoint: entrypoint };
  const { error: serviceError } = await supabase.from("hifield_cloud_services").update({ configuration, production_url: productionUrl, status: "live", updated_at: new Date().toISOString() }).eq("owner_id", ownerId).eq("service_id", service.service_id);
  if (serviceError) throw new Error("Worker deployed, but Hifield could not update its service record.");
  const { error: deploymentError } = await supabase.from("hifield_cloud_deployments").update({
    status: "live", artifact_ref: scriptName, preview_url: productionUrl, commit_sha: typeof sourceFile.sha === "string" ? sourceFile.sha : null,
    build_log: "Uploaded a single-file ES module from public GitHub branch " + branch + ". npm dependencies and build commands are not supported by this initial adapter.",
    finished_at: new Date().toISOString(),
  }).eq("owner_id", ownerId).eq("deployment_id", deploymentId);
  if (deploymentError) throw new Error("Worker deployed, but Hifield could not update deployment history.");
  await supabase.from("hifield_cloud_logs").insert({ service_id: service.service_id, deployment_id: deploymentId, owner_id: ownerId, level: "info", source: "deploy", message: "Cloudflare Worker " + scriptName + " uploaded from " + branch + ":" + filePath });
  return { scriptName, productionUrl };
}

function safeRelativeDirectory(value: unknown, fallback: string): string {
  if (typeof value !== "string" || !value.trim()) return fallback;
  const normalized = value.trim().replace(/^\/+/, "").replace(/\/+$/, "");
  if (!normalized) return fallback;
  const segments = normalized.split("/");
  if (segments.some((segment) => segment === "." || segment === ".." || !/^[A-Za-z0-9_-][A-Za-z0-9._-]*$/.test(segment))) {
    throw new Error("Build directory must be a safe relative path without dot segments.");
  }
  return segments.join("/");
}

function safeRootDirectory(value: unknown): string {
  if (typeof value !== "string" || !value.trim() || value.trim() === "/" || value.trim() === ".") return "/";
  return "/" + safeRelativeDirectory(value, "");
}

async function githubRepositoryDetails(repositoryUrl: string) {
  const parsed = new URL(repositoryUrl);
  const parts = parsed.pathname.split("/").filter(Boolean);
  if (parts.length !== 2) throw new Error("Use a repository URL in the form https://github.com/owner/repository.");
  const owner = parts[0];
  const repoName = parts[1].replace(/\.git$/i, "");
  const response = await fetch("https://api.github.com/repos/" + encodeURIComponent(owner) + "/" + encodeURIComponent(repoName), {
    headers: { Accept: "application/vnd.github+json", "User-Agent": "Hifield-Cloud" },
  });
  if (!response.ok) {
    if (response.status === 404) throw new Error("This first static-site adapter supports public GitHub repositories only. Private-repository authorization and metadata lookup are not implemented yet.");
    throw new Error("GitHub repository lookup failed (" + response.status + ").");
  }
  const data = await response.json();
  if (data.private) throw new Error("Private repository deployment requires Cloudflare GitHub App repository access.");
  return {
    owner: String(data.owner.login),
    ownerId: String(data.owner.id),
    repoName: String(data.name),
    repoId: String(data.id),
    defaultBranch: String(data.default_branch || "main"),
  };
}

async function refreshPagesServiceStatus(service: Record<string, any>, ownerId: string) {
  const projectName = service.configuration?.cloudflare_pages_project;
  if (!projectName || !Deno.env.get("HIFIELD_CLOUD_CF_API_TOKEN")) return service;
  try {
    const remote = await cloudflarePagesApi("GET", "/accounts/" + cloudflareAccountId + "/pages/projects/" + projectName + "/deployments?per_page=10");
    const latest = Array.isArray(remote) ? remote[0] : null;
    if (!latest) return service;
    const stage = latest.latest_stage || {};
    const status = stage.status === "success" && stage.name === "deploy" ? "live"
      : stage.status === "failure" || stage.status === "failed" ? "failed" : "building";
    const { data: recent } = await supabase.from("hifield_cloud_deployments").select("deployment_id")
      .eq("owner_id", ownerId).eq("service_id", service.service_id).order("created_at", { ascending: false }).limit(1).maybeSingle();
    if (recent?.deployment_id) {
      await supabase.from("hifield_cloud_deployments").update({
        status,
        artifact_ref: latest.id || null,
        preview_url: latest.url || null,
        commit_sha: latest.deployment_trigger?.metadata?.commit_hash || null,
        commit_message: latest.deployment_trigger?.metadata?.commit_message || null,
        finished_at: status === "live" || status === "failed" ? (latest.modified_on || new Date().toISOString()) : null,
      }).eq("owner_id", ownerId).eq("deployment_id", recent.deployment_id);
    }
    const productionUrl = service.production_url || ("https://" + projectName + ".pages.dev");
    await supabase.from("hifield_cloud_services").update({
      status, production_url: productionUrl, updated_at: new Date().toISOString(),
    }).eq("owner_id", ownerId).eq("service_id", service.service_id);
    return { ...service, status, production_url: productionUrl };
  } catch (error) {
    console.warn("Cloudflare Pages status refresh failed:", error);
    return service;
  }
}

async function connectStaticSiteToPages(service: Record<string, any>, deploymentId: string, ownerId: string) {
  const token = Deno.env.get("HIFIELD_CLOUD_CF_API_TOKEN") ?? "";
  if (!token) throw new Error("Add HIFIELD_CLOUD_CF_API_TOKEN to Supabase Edge Function secrets before connecting a repository.");
  if (!service.repository_url) throw new Error("Connect a GitHub repository before deploying.");
  const git = await githubRepositoryDetails(service.repository_url);
  const projectName = "hf-" + String(service.service_id).slice(0, 16).toLowerCase();
  const branch = String(service.repository_branch || git.defaultBranch || "main");
  const outputDirectory = safeRelativeDirectory(service.configuration?.output_directory, "dist");
  const rootDirectory = safeRootDirectory(service.root_directory);
  const existing = await supabase.from("hifield_cloud_services").select("configuration")
    .eq("owner_id", ownerId).eq("service_id", service.service_id).maybeSingle();
  const priorProject = existing.data?.configuration?.cloudflare_pages_project;
  if (priorProject) throw new Error("This site is already connected to Cloudflare Pages. Push a commit to its GitHub branch to trigger the next build.");

  const project = await cloudflarePagesApi("POST", "/accounts/" + cloudflareAccountId + "/pages/projects", {
    name: projectName,
    production_branch: branch,
    build_config: {
      build_command: String(service.build_command || "npm run build"),
      destination_dir: outputDirectory,
      root_dir: rootDirectory,
      build_caching: true,
    },
    source: {
      type: "github",
      config: {
        deployments_enabled: true,
        owner: git.owner,
        owner_id: git.ownerId,
        repo_name: git.repoName,
        repo_id: git.repoId,
        production_branch: branch,
        pr_comments_enabled: false,
        production_deployments_enabled: true,
        preview_deployment_setting: "all",
        preview_branch_includes: ["*"],
        preview_branch_excludes: [],
        path_includes: ["*"],
        path_excludes: [],
      },
    },
  });

  const latest = project.latest_deployment || null;
  const stage = latest?.latest_stage || null;
  const status = stage?.status === "success" && stage?.name === "deploy" ? "live"
    : stage?.status === "failure" || stage?.status === "failed" ? "failed" : "building";
  const productionUrl = project.subdomain ? "https://" + project.subdomain : "https://" + projectName + ".pages.dev";
  const configuration = {
    ...(service.configuration || {}),
    cloudflare_provider: "pages",
    cloudflare_pages_project: projectName,
    cloudflare_pages_project_id: project.id || null,
    github_owner: git.owner,
    github_repo: git.repoName,
    output_directory: outputDirectory,
  };
  const { error: serviceError } = await supabase.from("hifield_cloud_services").update({
    configuration,
    production_url: productionUrl,
    status,
    updated_at: new Date().toISOString(),
  }).eq("owner_id", ownerId).eq("service_id", service.service_id);
  if (serviceError) throw new Error("Cloudflare Pages was connected, but Hifield could not update the service record.");

  const { error: deploymentError } = await supabase.from("hifield_cloud_deployments").update({
    status,
    artifact_ref: latest?.id || null,
    preview_url: latest?.url || productionUrl,
    commit_sha: latest?.deployment_trigger?.metadata?.commit_hash || null,
    commit_message: latest?.deployment_trigger?.metadata?.commit_message || null,
    build_log: "GitHub repository connected to Cloudflare Pages. Builds run in Cloudflare's isolated build environment on pushes to " + branch + ".",
    finished_at: status === "live" || status === "failed" ? new Date().toISOString() : null,
  }).eq("owner_id", ownerId).eq("deployment_id", deploymentId);
  if (deploymentError) throw new Error("Cloudflare Pages was connected, but Hifield could not update deployment history.");

  await supabase.from("hifield_cloud_logs").insert({
    service_id: service.service_id, deployment_id: deploymentId, owner_id: ownerId,
    level: "info", source: "build", message: "GitHub connected to Cloudflare Pages project " + projectName + ".",
  });
  return { project, status, productionUrl, projectName, latestDeployment: latest };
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
      const services = await Promise.all((data ?? []).map((service: Record<string, any>) => refreshPagesServiceStatus(service, ownerId)));
      return reply({ services }, 200, origin);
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
        root_directory: typeof body.root_directory === "string" && body.root_directory.length <= 240 ? body.root_directory : (body.service_type === "static_site" ? "/" : "."),
        build_command: typeof body.build_command === "string" ? body.build_command.slice(0, 500) : (body.service_type === "static_site" ? "npm run build" : null),
        start_command: typeof body.start_command === "string" ? body.start_command.slice(0, 500) : null,
        region: typeof body.region === "string" ? body.region.slice(0, 80) : "auto",
        plan: "free", status: "draft",
        configuration: { output_directory: typeof body.output_directory === "string" && /^[A-Za-z0-9._/-]{1,120}$/.test(body.output_directory) ? body.output_directory : "dist", worker_entrypoint: typeof body.worker_entrypoint === "string" && /^[A-Za-z0-9._/-]{1,180}$/.test(body.worker_entrypoint) ? body.worker_entrypoint : "worker.js" },
      };
      // Make service creation idempotent: browser retries and local-draft migration
      // must return the existing owner-scoped service instead of failing on the unique name.
      const { data: existingService, error: lookupError } = await supabase.from("hifield_cloud_services")
        .select("*").eq("owner_id", ownerId).eq("name", payload.name).maybeSingle();
      if (lookupError) throw lookupError;
      if (existingService) {
        return reply({ service: existingService, already_exists: true, runtime_state: "not_deployed" }, 200, origin);
      }
      const { data, error } = await supabase.from("hifield_cloud_services").insert(payload).select("*").single();
      if (error) {
        if (error.code === "23505") {
          const { data: racedService } = await supabase.from("hifield_cloud_services")
            .select("*").eq("owner_id", ownerId).eq("name", payload.name).maybeSingle();
          if (racedService) return reply({ service: racedService, already_exists: true, runtime_state: "not_deployed" }, 200, origin);
        }
        throw error;
      }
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
        if (!((service.service_type === "static_site" && service.runtime === "static_assets") || (service.service_type === "worker" && service.runtime === "cloudflare_worker"))) {
          return fail(422, "This runtime is not enabled yet. Static sites and single-file Cloudflare Workers are supported; container, private, background and cron runtimes remain queued.", origin);
        }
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
        await supabase.from("hifield_cloud_services").update({
          latest_deployment_id: deploymentId, status: "queued", updated_at: new Date().toISOString(),
        }).eq("owner_id", ownerId).eq("service_id", serviceId);

        try {
          const isWorker = service.runtime === "cloudflare_worker";
          const connected = isWorker
            ? await deployCloudflareWorker(service, deploymentId, ownerId)
            : await connectStaticSiteToPages(service, deploymentId, ownerId);
          const status = isWorker ? "live" : connected.status;
          const productionUrl = connected.productionUrl;
          const auditRecorded = await audit(ownerId, isWorker ? "deployment.uploaded_to_cloudflare_workers" : "deployment.connected_to_cloudflare_pages", "deployment", deploymentId, {
            provider: isWorker ? "cloudflare_workers" : "cloudflare_pages", status,
          });
          return reply({
            deployment: { ...data, status, artifact_ref: isWorker ? connected.scriptName : connected.latestDeployment?.id || null, preview_url: isWorker ? productionUrl : connected.latestDeployment?.url || productionUrl },
            service_status: status, production_url: productionUrl, provider: isWorker ? "cloudflare_workers" : "cloudflare_pages",
            audit_recorded: auditRecorded, execution: isWorker ? "single_file_worker_upload" : "cloudflare_isolated_git_build",
            message: isWorker ? "Single-file JavaScript Worker uploaded to Cloudflare. Future Git pushes require a manual redeploy in this initial adapter." : "GitHub is connected to Cloudflare Pages. Cloudflare builds the selected branch in its isolated build environment and automatically rebuilds on future pushes.",
          }, 202, origin);
        } catch (error) {
          const message = error instanceof Error ? error.message : "Static site connection failed.";
          await supabase.from("hifield_cloud_deployments").update({
            status: "failed", error_summary: message.slice(0, 500), build_log: message.slice(0, 2000), finished_at: new Date().toISOString(),
          }).eq("owner_id", ownerId).eq("deployment_id", deploymentId);
          await supabase.from("hifield_cloud_services").update({ status: "failed", updated_at: new Date().toISOString() })
            .eq("owner_id", ownerId).eq("service_id", serviceId);
          await audit(ownerId, "deployment.failed", "deployment", deploymentId, { reason: message.slice(0, 240) });
          return fail(502, message, origin);
        }
      }

      if (parts[2] === "deployments" && req.method === "GET" && parts.length === 3) {
        const projectName = service.configuration?.cloudflare_pages_project;
        if (projectName) {
          try {
            const remote = await cloudflarePagesApi("GET", "/accounts/" + cloudflareAccountId + "/pages/projects/" + projectName + "/deployments?per_page=10");
            const latest = Array.isArray(remote) ? remote[0] : null;
            if (latest) {
              const stage = latest.latest_stage || {};
              const remoteStatus = stage.status === "success" && stage.name === "deploy" ? "live"
                : stage.status === "failure" || stage.status === "failed" ? "failed" : "building";
              const { data: recent } = await supabase.from("hifield_cloud_deployments").select("deployment_id")
                .eq("owner_id", ownerId).eq("service_id", serviceId).order("created_at", { ascending: false }).limit(1).maybeSingle();
              if (recent?.deployment_id) {
                await supabase.from("hifield_cloud_deployments").update({
                  status: remoteStatus, artifact_ref: latest.id || null, preview_url: latest.url || null,
                  commit_sha: latest.deployment_trigger?.metadata?.commit_hash || null,
                  commit_message: latest.deployment_trigger?.metadata?.commit_message || null,
                  finished_at: remoteStatus === "live" || remoteStatus === "failed" ? (latest.modified_on || new Date().toISOString()) : null,
                }).eq("owner_id", ownerId).eq("deployment_id", recent.deployment_id);
              }
              await supabase.from("hifield_cloud_services").update({
                status: remoteStatus, production_url: "https://" + projectName + ".pages.dev", updated_at: new Date().toISOString(),
              }).eq("owner_id", ownerId).eq("service_id", serviceId);
            }
          } catch (syncError) {
            console.warn("Cloudflare Pages deployment status refresh failed:", syncError);
          }
        }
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
