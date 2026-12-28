import React,{useCallback,useEffect,useState} from "react";
import {Activity,ArrowUpRight,Check,CloudUpload,Database,Layers3,LogOut,RefreshCw,ShieldCheck,Workflow,Zap} from "lucide-react";
import "./ProductionControlCenter.css";
import FilmPipelineConsole from "./FilmPipelineConsole.jsx";
import AutonomousFilmCreator from "./AutonomousFilmCreator.jsx";

export default function ProductionControlCenter({apiBase,onActingTrack,projectId}){
  const [token,setToken]=useState(()=>localStorage.getItem("hifield-platform-token")||"");
  const [user,setUser]=useState(()=>{try{return JSON.parse(localStorage.getItem("hifield-platform-user"))||null}catch{return null}});
  const [mode,setMode]=useState("login"),[email,setEmail]=useState(""),[password,setPassword]=useState("");
  const [tab,setTab]=useState("overview"),[busy,setBusy]=useState(false),[error,setError]=useState(""),[notice,setNotice]=useState("");
  const [usage,setUsage]=useState(null),[catalog,setCatalog]=useState(null),[routes,setRoutes]=useState(null),[providerHealth,setProviderHealth]=useState(null);
  const [kind,setKind]=useState("scene_generation"),[payload,setPayload]=useState('{"project":"current","priority":"normal"}'),[job,setJob]=useState(null);
  const [file,setFile]=useState(null),[uploaded,setUploaded]=useState(null);

  const studioRequest=useCallback(async(path,body)=>{
    const response=await fetch(apiBase+path,{method:"POST",headers:{...(token?{Authorization:"Bearer "+token}:{}),"Content-Type":"application/json"},body:JSON.stringify(body)});
    const data=await response.json().catch(()=>({}));
    if(!response.ok)throw new Error(data.detail||data.message||"Creative workflow request failed.");
    return data;
  },[apiBase,token]);

  const request=useCallback(async(path,options={})=>{
    const response=await fetch(apiBase+"/api/v1/platform"+path,{...options,headers:{...(token?{Authorization:"Bearer "+token}:{}),"Content-Type":"application/json",...(options.headers||{})}});
    const data=await response.json().catch(()=>({}));
    if(!response.ok)throw new Error(data.detail||"Platform request failed.");
    return data;
  },[apiBase,token]);

  const refresh=useCallback(async()=>{
    if(!token)return;
    setBusy(true);setError("");
    try{
      const [me,ledger,providers,modelRoutes,health]=await Promise.all([request("/auth/me"),request("/usage"),request("/providers/catalog"),request("/providers/routes"),request("/providers/health")]);
      setUser(me);localStorage.setItem("hifield-platform-user",JSON.stringify(me));setUsage(ledger);setCatalog(providers);setRoutes(modelRoutes);setProviderHealth(health);
    }catch(e){
      setError(e.message);
      if(/authentication|token|expired/i.test(e.message)){setToken("");setUser(null);localStorage.removeItem("hifield-platform-token");localStorage.removeItem("hifield-platform-user");}
    }finally{setBusy(false);}
  },[token,request]);

  useEffect(()=>{if(token)refresh();},[token,refresh]);

  async function authenticate(e){
    e.preventDefault();setBusy(true);setError("");setNotice("");
    try{
      const data=await request("/auth/"+mode,{method:"POST",body:JSON.stringify({email,password})});
      setToken(data.access_token);setUser(data.user);localStorage.setItem("hifield-platform-token",data.access_token);localStorage.setItem("hifield-platform-user",JSON.stringify(data.user));setPassword("");setNotice("Account authenticated successfully.");
    }catch(err){setError(err.message);}finally{setBusy(false);}
  }
  function signOut(){setToken("");setUser(null);setUsage(null);setCatalog(null);setRoutes(null);localStorage.removeItem("hifield-platform-token");localStorage.removeItem("hifield-platform-user");setNotice("Signed out.");}
  async function enqueue(e){
    e.preventDefault();setBusy(true);setError("");setJob(null);
    try{const parsed=JSON.parse(payload||"{}");setJob(await request("/jobs",{method:"POST",body:JSON.stringify({kind,payload:parsed})}));setNotice("Job accepted into the persistent queue.");}
    catch(err){setError(err instanceof SyntaxError?"Payload must be valid JSON.":err.message);}finally{setBusy(false);}
  }
  async function upload(e){
    e.preventDefault();if(!file)return;setBusy(true);setError("");setUploaded(null);
    try{
      const intent=await request("/storage/upload-intent",{method:"POST",body:JSON.stringify({filename:file.name,content_type:file.type||"application/octet-stream"})});
      const response=await fetch(intent.upload_url,{method:"PUT",headers:{"Content-Type":file.type||"application/octet-stream"},body:file});
      if(!response.ok)throw new Error("Upload failed. Verify S3 bucket CORS and permissions.");
      setUploaded({name:file.name,key:intent.object_key,storage:intent.storage});setNotice("Asset uploaded to cloud storage.");
    }catch(err){setError(err.message);}finally{setBusy(false);}
  }

  const total=usage?.totals||{};
  return <section className="pcc-workspace">
    <div className="pcc-intro"><div><div className="eyebrow">STUDIO OPERATIONS / PLATFORM</div><h2>Production, under your control.</h2><p>Account access, provider readiness, usage metering, background work and cloud asset uploads.</p></div><div className="pcc-orb"><Activity size={29}/></div></div>
    {!user?<div className="pcc-auth-grid">
      <div className="panel pcc-panel"><div className="eyebrow">HIFIELD ACCOUNT</div><h3>{mode==="login"?"Welcome back.":"Create your studio account."}</h3><p>Access platform services with your Hifield account. Passwords must contain at least 12 characters.</p>
        <form className="pcc-form" onSubmit={authenticate}><label>EMAIL<input type="email" required autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} placeholder="you@example.com"/></label><label>PASSWORD<input type="password" required minLength={mode==="register"?12:1} autoComplete={mode==="login"?"current-password":"new-password"} value={password} onChange={e=>setPassword(e.target.value)} placeholder={mode==="register"?"At least 12 characters":"Your password"}/></label><button className="primary-button" disabled={busy}>{busy?"Please wait…":mode==="login"?"Sign in":"Create account"} <ArrowUpRight size={14}/></button></form>
        <button className="text-button" onClick={()=>{setMode(mode==="login"?"register":"login");setError("");}}>{mode==="login"?"New to Hifield? Create an account":"Already registered? Sign in"}</button><p className="story-note">Registration requires HIFIELD_AUTH_SECRET (32+ characters) on the backend.</p>
      </div>
      <div className="panel pcc-panel"><div className="eyebrow">CONTROL CENTER</div><h3>One place for studio operations.</h3><div className="pcc-feature"><span><Check/> Usage and estimated cost ledger</span><span><Check/> Provider configuration visibility</span><span><Check/> Persistent background job queue</span><span><Check/> Private cloud upload intent</span></div><p className="story-note">Only platform endpoints are currently protected by account authentication. Legacy project, generation and render APIs are not yet tenant-secured; this development backend must not be exposed publicly.</p></div>
    </div>:<>
      <div className="pcc-account"><div><span className="pcc-live"/><b>{user?.email}</b><small>Authenticated studio account</small></div><div><button className="outline-button" onClick={refresh} disabled={busy}><RefreshCw size={13}/>{busy?"Refreshing":"Refresh data"}</button><button className="text-button" onClick={signOut}><LogOut size={14}/> Sign out</button></div></div>
      <div className="pcc-tabs">{["overview","providers","jobs","storage","film"].map(x=><button key={x} className={tab===x?"active":""} onClick={()=>setTab(x)}>{x}</button>)}</div>
      {tab==="overview"&&<>
        <div className="pcc-metrics"><div className="stat-card"><div className="stat-label">Estimated spend</div><div className="stat-number">${Number(total.cost||0).toFixed(4)}</div><small>USD · configured rates only</small></div><div className="stat-card"><div className="stat-label">Internal credits used</div><div className="stat-number">{Number(total.credits||0).toFixed(2)}</div><small>Hifield metering units</small></div><div className="stat-card"><div className="stat-label">Usage events</div><div className="stat-number">{total.events||0}</div><small>Account-linked events</small></div></div>
        <div className="pcc-columns"><div className="panel pcc-panel"><div className="eyebrow">USAGE BY MODEL</div><h3>Consumption ledger</h3>{usage?.by_model?.length?<div className="pcc-table">{usage.by_model.map((x,i)=><div key={i}><span><b>{x.model}</b><small>{x.provider} · {x.task} · {x.units} {x.unit_type}</small></span><strong>${Number(x.cost_usd).toFixed(4)}</strong></div>)}</div>:<p className="story-note">No account-linked usage events yet. Legacy generation requests are not automatically attributed to this account.</p>}</div>
        <div className="panel pcc-panel"><div className="eyebrow">PRODUCTION STATUS</div><h3>Studio readiness</h3><div className="pcc-status"><span>Account authentication <b>Active</b></span><span>Provider catalogue <b>{catalog?"Loaded":"Not loaded"}</b></span><span>Worker queue <b>SQLite queue</b></span><span>Cloud upload <b>{catalog?.configured?.storage?"Configured":"Not reported by API"}</b></span></div><p className="story-note">{usage?.note||"Costs are estimates when pricing rates are configured. Internal credits are not provider credits."}</p></div></div>
      </>}
      {tab==="providers"&&<><div className="panel pcc-panel"><div className="eyebrow">ROUTE HEALTH</div><h3>Unified provider gateway</h3>{providerHealth?.modalities?<div className="pcc-status">{Object.entries(providerHealth.modalities).map(([k,v])=><span key={k}>{k}<b className={v.configured?"ready":""}>{v.configured?"Configured":"Not configured"}</b></span>)}</div>:<p className="story-note">Refresh to inspect provider route configuration.</p>}<p className="story-note">{providerHealth?.note||"Configuration-only health check; no vendor requests or charges are made."}</p></div><div className="pcc-columns"><div className="panel pcc-panel"><div className="eyebrow">PROVIDER CATALOGUE</div><h3>Configured capabilities</h3>{catalog?<div className="pcc-status">{Object.entries(catalog.configured||{}).map(([k,v])=><span key={k}>{k}<b className={v?"ready":""}>{v?"Configured":"Not configured"}</b></span>)}</div>:<p className="story-note">Refresh to load provider status.</p>}<p className="story-note">{catalog?.note}</p></div><div className="panel pcc-panel"><div className="eyebrow">MODEL ROUTING</div><h3>Configured routes</h3>{routes?.routes?Object.entries(routes.routes).map(([k,v])=><div className="pcc-route" key={k}><b>{k}</b><span>{v.primary?.provider} / {v.primary?.model}</span><small>{v.fallbacks?.length||0} fallback candidates · {v.strategy}</small></div>):<p className="story-note">No route data loaded.</p>}<p className="story-note">Provider credentials are never displayed. Route changes are managed through backend environment variables.</p></div></div></>}
      {tab==="jobs"&&<div className="pcc-columns"><div className="panel pcc-panel"><div className="eyebrow">BACKGROUND WORK</div><h3>Submit a queue job</h3><form className="pcc-form" onSubmit={enqueue}><label>JOB TYPE<input value={kind} onChange={e=>setKind(e.target.value)} required maxLength={80}/></label><label>JSON PAYLOAD<textarea rows={6} value={payload} onChange={e=>setPayload(e.target.value)}/></label><button className="primary-button" disabled={busy}>{busy?"Submitting…":"Add to queue"} <ArrowUpRight size={14}/></button></form>{job&&<div className="pcc-result"><b>Job accepted · {job.status}</b><small>{job.job_id}</small><small>{job.message}</small></div>}</div><div className="panel pcc-panel"><div className="eyebrow">WORKER MODEL</div><h3>Persistent queue</h3><p>Jobs are stored in SQLite and can be claimed by a worker authenticated with HIFIELD_WORKER_SECRET.</p><div className="pcc-status"><span>Queue persistence <b>Enabled</b></span><span>Lease duration <b>5 minutes</b></span><span>Execution dispatcher <b>Not implemented</b></span><span>Job listing API <b>Not implemented</b></span></div><p className="story-note">Queue acceptance does not mean a job has been executed.</p></div></div>}
      {tab==="storage"&&<div className="pcc-columns"><div className="panel pcc-panel"><div className="eyebrow">CLOUD ASSET STORAGE</div><h3>Upload an asset</h3><form className="pcc-form" onSubmit={upload}><label>CHOOSE FILE<input type="file" required onChange={e=>setFile(e.target.files?.[0]||null)}/></label><button className="primary-button" disabled={busy||!file}><CloudUpload size={15}/>{busy?"Uploading…":"Upload to cloud storage"}</button></form>{uploaded&&<div className="pcc-result"><b>Uploaded · {uploaded.name}</b><small>{uploaded.storage} · {uploaded.key}</small></div>}<p className="story-note">Requires HIFIELD_S3_BUCKET, AWS credentials, boto3 and compatible bucket CORS.</p></div><div className="panel pcc-panel"><div className="eyebrow">STORAGE STATUS</div><h3>Cloud readiness</h3><p>Uploads use a short-lived presigned S3 PUT URL and a user-scoped object key.</p><div className="pcc-status"><span>Upload intent <b>Available</b></span><span>Object browser <b>Not implemented</b></span><span>Download API <b>Not implemented</b></span><span>Malware scanning <b>Not implemented</b></span></div></div></div>}
      {tab==="film"&&<><AutonomousFilmCreator request={request} studioRequest={studioRequest} projectId={projectId}/><FilmPipelineConsole request={request} apiBase={apiBase} onActingTrack={onActingTrack}/></>}
      {error&&<div className="engine-error">{error}</div>}{notice&&<div className="pcc-result">{notice}</div>}
    </>}
    <div className="pcc-footnote"><ShieldCheck size={14}/> Platform services are authenticated. Legacy APIs remain outside tenant authorization until the security migration is complete.</div>
  </section>;
}
