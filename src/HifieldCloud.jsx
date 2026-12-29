import React, { useEffect, useMemo, useState } from "react";
import { Activity, ArrowUpRight, Boxes, CircleDot, Clock3, Cloud, Code2, GitBranch, Globe2, HardDrive, Plus, Rocket, Server, Settings2, Terminal, X } from "lucide-react";
import "./HifieldCloud.css";
import { supabase } from "./supabaseClient.js";

const serviceKinds = [
  { id: "web_service", label: "Web service", detail: "Python/container API — not yet provisioned", icon: Globe2 },
  { id: "worker", label: "Edge Worker", detail: "Single-file JavaScript Cloudflare Worker", icon: Terminal },
  { id: "static_site", label: "Static site", detail: "Frontend sites and documentation", icon: Code2 },
  { id: "background_worker", label: "Background worker", detail: "Queue consumers and async processing", icon: Activity },
  { id: "private_service", label: "Private service", detail: "Internal APIs without public ingress", icon: Server },
  { id: "cron_job", label: "Cron job", detail: "Scheduled tasks", icon: Clock3 },
];

const starterServices = [
  { id: "hifield-api", name: "Hifield API", type: "web_service", runtime: "Container", status: "planned", detail: "FastAPI · Python", branch: "main" },
  { id: "hifield-render", name: "Film render worker", type: "background_worker", runtime: "Container", status: "planned", detail: "FFmpeg · Python", branch: "main" },
  { id: "hifield-studio", name: "Studio dashboard", type: "static_site", runtime: "Cloudflare Static Assets", status: "live", detail: "React · Vite", branch: "main", url: "https://hifield.pages.dev" },
];

export default function HifieldCloud() {
  const [services, setServices] = useState(() => { try { return [...JSON.parse(localStorage.getItem("hifield-cloud-drafts") || "[]"), ...starterServices]; } catch { return starterServices; } });
  const [apiStatus, setApiStatus] = useState("connecting");
  const apiBase = import.meta.env.VITE_HIFIELD_CLOUD_API_URL || "https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-cloud-api";
  async function cloudApi(path, options = {}) {
    const { data: { session } } = await supabase.auth.getSession();
    if (!session?.access_token) throw new Error("Sign in to manage Hifield Cloud services.");
    const headers = new Headers(options.headers || {});
    headers.set("Authorization", "Bearer " + session.access_token);
    headers.set("apikey", supabase.supabaseKey);
    if (options.body) headers.set("Content-Type", "application/json");
    const response = await fetch(apiBase + path, { ...options, headers });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || payload.detail || "Hifield Cloud API request failed (" + response.status + ").");
    return payload;
  }
  function mapRemoteService(service) {
    return {
      id: service.service_id, name: service.name, type: service.service_type,
      runtime: service.runtime === "static_assets" ? "Cloudflare Static Assets" : service.runtime === "cloudflare_worker" ? "Cloudflare Worker" : "Container (not provisioned)",
      status: service.status, detail: service.repository_url || "No repository connected",
      branch: service.repository_branch, repo: service.repository_url, url: service.production_url, remote: true,
      hasDeploymentAdapter: Boolean(service.configuration?.cloudflare_pages_project || service.configuration?.cloudflare_worker_script),
    };
  }
  useEffect(() => { try { localStorage.setItem("hifield-cloud-drafts", JSON.stringify(services.filter(service => String(service.id).startsWith("draft-")))); } catch {} }, [services]);
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        let payload = await cloudApi("/services");
        // Migrate older browser-only drafts into the authenticated control plane once.
        const localDrafts = (() => { try { return JSON.parse(localStorage.getItem("hifield-cloud-drafts") || "[]"); } catch { return []; } })();
        const knownNames = new Set((payload.services || []).map(service => String(service.name || "").toLowerCase()));
        for (const draft of localDrafts) {
          if (!draft?.name || knownNames.has(String(draft.name).toLowerCase())) continue;
          const serviceType = serviceKinds.some(item => item.id === draft.type) ? draft.type : "web_service";
          const created = await cloudApi("/services", {
            method: "POST",
            body: JSON.stringify({
              name: draft.name, service_type: serviceType, runtime: "container",
              repository_url: draft.repo || null, repository_branch: draft.branch || "main",
              root_directory: ".", build_command: "pip install -r engine/requirements.txt",
              start_command: "python engine/scripts/run_api_and_worker.py", region: "auto",
            }),
          });
          if (created.service) {
            knownNames.add(String(created.service.name).toLowerCase());
            payload.services = [...(payload.services || []), created.service];
          }
        }
        localStorage.removeItem("hifield-cloud-drafts");
        if (!active) return;
        setServices([...(payload.services || []).map(mapRemoteService), ...starterServices]);
        setApiStatus("connected");
      } catch {
        if (active) setApiStatus("offline");
      }
    })();
    return () => { active = false; };
  }, []);
  const [filter, setFilter] = useState("all");
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [kind, setKind] = useState("web_service");
  const [repo, setRepo] = useState("https://github.com/Haseebriasat7767/Hifield");
  const [branch, setBranch] = useState("main");
  const [outputDirectory, setOutputDirectory] = useState("dist");
  const [workerEntrypoint, setWorkerEntrypoint] = useState("examples/cloudflare-worker/worker.js");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");
  const visible = useMemo(() => filter === "all" ? services : services.filter(s => s.type === filter), [services, filter]);

  async function reloadServices() {
    const payload = await cloudApi("/services");
    setServices([...(payload.services || []).map(mapRemoteService), ...starterServices]);
  }

  async function requestDeployment(service) {
    setBusy(true);
    try {
      const payload = await cloudApi("/services/" + encodeURIComponent(service.id) + "/deployments", {
        method: "POST", body: JSON.stringify({ trigger_type: "manual" }),
      });
      setNotice(payload.message || "Cloudflare Pages deployment request accepted.");
      await reloadServices();
    } catch (error) {
      setNotice(error.message || "Deployment could not be started.");
      try { await reloadServices(); } catch {}
    } finally { setBusy(false); }
  }

  async function createService(event) {
    event.preventDefault();
    const clean = name.trim();
    if (!clean) return;
    if (kind === "worker") {
      if (!/^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/?$/.test(repo.trim())) { setNotice("Enter a public GitHub repository URL."); return; }
      setBusy(true);
      try {
        const created = await cloudApi("/services", { method: "POST", body: JSON.stringify({ name: clean, service_type: "worker", runtime: "cloudflare_worker", repository_url: repo.trim().replace(/\/$/, ""), repository_branch: branch.trim() || "main", root_directory: ".", worker_entrypoint: workerEntrypoint.trim() || "worker.js" }) });
        const service = created.service;
        setShowCreate(false); setName("");
        setNotice("Worker service saved. Starting Cloudflare deployment…");
        try {
          const deployed = await cloudApi("/services/" + encodeURIComponent(service.service_id) + "/deployments", { method: "POST", body: JSON.stringify({ trigger_type: "manual" }) });
          setNotice(deployed.message || "Worker deployed.");
        } catch (error) { setNotice("Worker saved, but deployment is blocked: " + (error.message || "Check Workers API token and entrypoint.")); }
        await reloadServices();
      } catch (error) { setNotice(error.message || "Could not create Worker service."); }
      finally { setBusy(false); }
      return;
    }
    if (kind !== "static_site") {
      setBusy(true);
      try {
        const created = await cloudApi("/services", {
          method: "POST",
          body: JSON.stringify({
            name: clean, service_type: kind, runtime: "container",
            repository_url: repo.trim() || null, repository_branch: branch.trim() || "main",
            root_directory: ".", build_command: "pip install -r engine/requirements.txt",
            start_command: "python engine/scripts/run_api_and_worker.py", region: "auto",
          }),
        });
        setServices(current => [mapRemoteService(created.service), ...current.filter(item => item.name !== clean)]);
        setName("");
        setShowCreate(false);
        setNotice("Service saved to Hifield Cloud. Container deployment is not enabled yet, so it remains a persistent draft; no paid resources were created.");
      } catch (error) {
        setNotice(error.message || "Could not save the service to Hifield Cloud.");
      } finally { setBusy(false); }
      return;
    }
    if (!/^https:\/\/github\.com\/[A-Za-z0-9_.-]+\/[A-Za-z0-9_.-]+\/?$/.test(repo.trim())) {
      setNotice("Enter a GitHub repository URL such as https://github.com/owner/repository.");
      return;
    }
    setBusy(true);
    try {
      const created = await cloudApi("/services", {
        method: "POST",
        body: JSON.stringify({
          name: clean, service_type: "static_site", runtime: "static_assets",
          repository_url: repo.trim().replace(/\/$/, ""), repository_branch: branch.trim() || "main",
          root_directory: "/", build_command: "npm run build", output_directory: outputDirectory.trim() || "dist",
        }),
      });
      const service = created.service;
      setShowCreate(false);
      setName("");
      setNotice("Static site saved. Connecting its GitHub repository to Cloudflare Pages…");
      try {
        const deployment = await cloudApi("/services/" + encodeURIComponent(service.service_id) + "/deployments", {
          method: "POST", body: JSON.stringify({ trigger_type: "manual" }),
        });
        setNotice(deployment.message || "GitHub connected. Cloudflare Pages is handling the initial build.");
      } catch (error) {
        setNotice("Service saved, but deployment setup is blocked: " + (error.message || "Check Cloudflare configuration."));
      }
      await reloadServices();
    } catch (error) {
      setNotice(error.message || "Could not create the static site.");
    } finally { setBusy(false); }
  }

  return <section className="cloud-page">
    <div className="cloud-hero">
      <div className="cloud-hero-copy">
        <div className="cloud-kicker"><Cloud size={14}/> HIFIELD PLATFORM</div>
        <h1>Hifield <span>Cloud</span></h1>
        <p>Build, deploy and operate your applications from one control plane.</p>
        <div className="cloud-hero-actions"><button className="cloud-primary" onClick={() => setShowCreate(true)}><Plus size={16}/> New service</button><span className="cloud-region"><CircleDot size={11}/> Free-first infrastructure</span><span className={"cloud-region cloud-api-state " + apiStatus}>{apiStatus === "connected" ? "Cloud API connected" : apiStatus === "connecting" ? "Connecting API…" : "API unavailable"}</span></div>
      </div>
      <div className="cloud-hero-art"><div className="cloud-orbit orbit-one"/><div className="cloud-orbit orbit-two"/><div className="cloud-core"><Cloud size={34}/></div><span className="orbit-label label-a">BUILD</span><span className="orbit-label label-b">DEPLOY</span><span className="orbit-label label-c">OBSERVE</span></div>
    </div>

    <div className="cloud-stats">
      <div><span>Services</span><b>{services.length}</b><small>Including local drafts</small></div>
      <div><span>Live deployments</span><b>{services.filter(s => s.status === "live").length}</b><small>Verified current hosting</small></div>
      <div><span>Build pipeline</span><b>Cloudflare Pages</b><small>Git-connected isolated builds</small></div>
      <div><span>Runtime capacity</span><b>Limited</b><small>Free-tier adapters only</small></div>
    </div>

    <div className="cloud-section-head"><div><div className="cloud-kicker">YOUR INFRASTRUCTURE</div><h2>Services</h2><p>Manage apps, workers and scheduled workloads.</p></div><button className="cloud-secondary" onClick={() => setShowCreate(true)}><Plus size={15}/> Create service</button></div>
    <div className="cloud-filters">{[["all","All services"],["web_service","Web services"],["static_site","Static sites"],["background_worker","Workers"],["private_service","Private"],["cron_job","Cron"]].map(([id,label])=><button key={id} className={filter===id?"selected":""} onClick={()=>setFilter(id)}>{label}</button>)}</div>
    <div className="cloud-service-list">{visible.map(service => <article className="cloud-service" key={service.id}>
      <div className="cloud-service-icon">{service.type==="static_site"?<Code2 size={19}/>:service.type==="background_worker"?<Activity size={19}/>:service.type==="cron_job"?<Clock3 size={19}/>:<Server size={19}/>}</div>
      <div className="cloud-service-main"><div className="cloud-service-title"><b>{service.name}</b><span className={"cloud-status "+service.status}>{service.status==="live"?"Live":["building","queued","cloning","deploying"].includes(service.status)?"Building":service.status==="failed"?"Failed":service.status==="planned"?"Planned":"Draft"}</span></div><p>{service.detail}</p><div className="cloud-service-meta"><span><GitBranch size={12}/>{service.branch}</span><span><Boxes size={12}/>{service.runtime}</span>{service.url&&<a href={service.url} target="_blank" rel="noreferrer">{service.url}<ArrowUpRight size={12}/></a>}</div></div>
      <div className="cloud-service-actions">{service.remote && service.repo && !service.hasDeploymentAdapter && <button className="cloud-icon-button" title="Connect repository and deploy" disabled={busy} onClick={()=>requestDeployment(service)}><Rocket size={16}/></button>}<button className="cloud-icon-button" title="Service settings" onClick={()=>setNotice("Service settings are being connected to the control-plane API.")}><Settings2 size={17}/></button></div>
    </article>)}</div>

    <div className="cloud-lower-grid">
      <article className="cloud-panel"><div className="cloud-panel-head"><div><div className="cloud-kicker">DEPLOYMENT PIPELINE</div><h3>From Git to production</h3></div><Rocket size={19}/></div><ol className="cloud-steps"><li className="done"><i/>Connect GitHub repository</li><li className="current"><i/>Create build and release jobs</li><li><i/>Provision isolated runtime</li><li><i/>Route traffic and issue TLS</li><li><i/>Stream logs and metrics</li></ol></article>
      <article className="cloud-panel"><div className="cloud-panel-head"><div><div className="cloud-kicker">PLATFORM COMPONENTS</div><h3>Control plane status</h3></div><Terminal size={19}/></div><div className="cloud-component"><span><HardDrive size={14}/> Metadata & ownership</span><b className="ok">Schema committed</b></div><div className="cloud-component"><span><GitBranch size={14}/> Git integration</span><b className="ok">Cloudflare Pages connected</b></div><div className="cloud-component"><span><Boxes size={14}/> Build runners</span><b className="ok">Isolated static builds</b></div><div className="cloud-component"><span><Server size={14}/> Runtime adapters</span><b>Partial</b></div><div className="cloud-component"><span><Activity size={14}/> Logs & metrics</span><b>Pending</b></div></article>
    </div>
    <p className="cloud-disclaimer">Static sites use Cloudflare Pages Git integration: Cloudflare checks out the selected repository, builds in its isolated build environment, and redeploys on pushes. The existing Hifield Studio project is verified live. New project creation requires a scoped Cloudflare API token in Supabase secrets. Other runtimes, custom domains, rollback controls and live log streaming are not connected yet.</p>

    {notice&&<div className="cloud-notice" role="status">{notice}<button onClick={()=>setNotice("")} aria-label="Dismiss"><X size={14}/></button></div>}
    {showCreate&&<div className="cloud-modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)setShowCreate(false);}}><form className="cloud-modal" onSubmit={createService}>
      <div className="cloud-modal-top"><div><div className="cloud-kicker">NEW SERVICE</div><h2>Create a service</h2></div><button type="button" className="cloud-icon-button" onClick={()=>setShowCreate(false)}><X size={18}/></button></div>
      <label>Service name<input required value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. My API"/></label>
      <label>Service type<select value={kind} onChange={e=>setKind(e.target.value)}>{serviceKinds.map(s=><option value={s.id} key={s.id}>{s.label}</option>)}</select></label>
      <label>Git repository URL<input value={repo} onChange={e=>setRepo(e.target.value)} placeholder="https://github.com/owner/repository"/></label>
      <label>Branch<input value={branch} onChange={e=>setBranch(e.target.value||"main")}/></label>
      {kind === "static_site" && <label>Build output directory<input value={outputDirectory} onChange={e=>setOutputDirectory(e.target.value)} placeholder="dist"/></label>}
      <div className="cloud-modal-warning">{kind === "static_site" ? "Connects this GitHub repository to Cloudflare Pages. Cloudflare runs isolated builds and automatically deploys future pushes. Free-tier limits apply; no paid resources are created." : kind === "worker" ? "Uploads one JavaScript ES module from a public GitHub repository to Cloudflare Workers. Entry file must export a default fetch handler; npm dependencies/build steps are not supported yet. Requires a Workers Scripts:Edit token." : "This creates a saved service draft only. Container runtime is not enabled; no paid resources are created."}</div>
      <div className="cloud-modal-actions"><button type="button" className="cloud-secondary" onClick={()=>setShowCreate(false)}>Cancel</button><button type="submit" className="cloud-primary" disabled={busy}><Plus size={15}/>{busy ? "Connecting…" : kind === "static_site" ? "Connect & deploy" : "Create draft"}</button></div>
    </form></div>}
  </section>;
}
