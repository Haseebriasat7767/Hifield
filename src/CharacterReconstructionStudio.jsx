import React,{useMemo,useState} from "react";
import {Box,Check,Download,ExternalLink,RefreshCw,Sparkles,TriangleAlert} from "lucide-react";
import "./CharacterReconstructionStudio.css";

export default function CharacterReconstructionStudio({apiBase}){
  const [name,setName]=useState("");
  const [referenceUrl,setReferenceUrl]=useState("");
  const [view,setView]=useState("front");
  const [identity,setIdentity]=useState('{"hair":"", "costume":"", "distinctive_features":""}');
  const [brief,setBrief]=useState(null);
  const [generation,setGeneration]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");
  const token=useMemo(()=>localStorage.getItem("hifield-platform-token")||"",[]);
  const request=async(path,options={})=>{
    const response=await fetch(apiBase+"/api/v1/platform"+path,{...options,headers:{...(token?{Authorization:"Bearer "+token}:{}),"Content-Type":"application/json",...(options.headers||{})}});
    const data=await response.json().catch(()=>({}));
    if(!response.ok)throw new Error(data.detail||"Character reconstruction request failed.");
    return data;
  };
  const create=async(e)=>{
    e.preventDefault();setBusy(true);setError("");setNotice("");setGeneration(null);
    try{
      const identityProfile={stable_traits:JSON.parse(identity||"{}")};
      const created=await request("/characters/reconstruction/brief",{method:"POST",body:JSON.stringify({character_name:name,references:[{image_url:referenceUrl,view,is_primary:true}],identity_profile:identityProfile,target:"rigged_glb",style:"cinematic_stylized"})});
      setBrief(created);
      const submitted=await request("/characters/reconstruction/briefs/"+encodeURIComponent(created.brief_id)+"/generate",{method:"POST",body:JSON.stringify({ai_model:"meshy-t3-preview",texture_model:"meshy-7",pose_mode:"a-pose"})});
      setGeneration(submitted);
      setNotice("3D generation submitted to Meshy. Refresh status while the provider processes the model.");
    }catch(err){setError(err.message)}
    finally{setBusy(false)}
  };
  const refresh=async()=>{
    if(!generation?.generation_id)return;
    setBusy(true);setError("");
    try{const latest=await request("/characters/reconstruction/generations/"+encodeURIComponent(generation.generation_id));setGeneration(latest);setNotice(latest.status==="succeeded"?"GLB model generated and saved to Hifield.":latest.status==="failed"?"Provider generation failed. Review the error below.":"Generation is "+latest.status+" ("+(latest.progress||0)+"%).")}
    catch(err){setError(err.message)}finally{setBusy(false)}
  };
  return <section className="reconstruction-workspace">
    <div className="story-intro"><div><div className="eyebrow">NEURAL CHARACTER LAB / 3D GENERATION</div><h2>Turn a character reference into a 3D asset.</h2><p>Submit a character image to Meshy, generate a textured 3D mesh and bring the resulting GLB into Hifield's character pipeline.</p></div><div className="story-orb"><Box size={32}/></div></div>
    {!token&&<div className="reconstruction-alert"><TriangleAlert size={17}/> Sign in through Production Control Center first. This generation endpoint requires an authenticated account.</div>}
    <div className="reconstruction-grid">
      <form className="story-form" onSubmit={create}>
        <div className="story-form-heading"><span>CHARACTER REFERENCE</span><span className="draft-pill">MESHY API V2</span></div>
        <label>CHARACTER NAME<input required minLength={1} maxLength={120} value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. Maya Voss"/></label>
        <label>PUBLIC IMAGE URL<input required type="text" value={referenceUrl} onChange={e=>setReferenceUrl(e.target.value)} placeholder="https://your-domain.com/media/maya-front.png"/></label>
        <label>REFERENCE VIEW<select value={view} onChange={e=>setView(e.target.value)}><option value="front">Front</option><option value="three_quarter">Three-quarter</option><option value="left">Left side</option><option value="right">Right side</option><option value="back">Back</option><option value="full_body">Full body</option><option value="closeup">Face close-up</option></select></label>
        <label>IDENTITY LOCKS (JSON)<textarea rows={4} value={identity} onChange={e=>setIdentity(e.target.value)}/></label>
        <button className="primary-button story-submit" type="submit" disabled={busy||!token}><Sparkles size={16}/>{busy?"Submitting generation...":"Generate 3D character"} <ExternalLink size={14}/></button>
        <p className="story-note">Generation uses the selected primary image only. Local /media references must be publicly reachable through HIFIELD_PUBLIC_BASE_URL. Meshy may consume provider credits; check its pricing and balance before submitting.</p>
        {error&&<div className="engine-error">{error}</div>}
        {notice&&<div className="reconstruction-notice"><Check size={15}/>{notice}</div>}
      </form>
      <div className="reconstruction-results">
        <div className="story-preview-top"><div><div className="eyebrow">GENERATION MONITOR</div><h3>{generation?.character_name||name||"3D character output"}</h3></div><span className="preview-number">{generation?String(generation.progress||0).padStart(3,"0")+"%":"—"}</span></div>
        {generation?<div className="reconstruction-output">
          <div className="reconstruction-status"><span className={"reconstruction-dot "+generation.status}/><b>{(generation.status||"queued").replaceAll("_"," ").toUpperCase()}</b><span>{generation.provider||"meshy"} · {generation.model||"3D model"}</span></div>
          <div className="reconstruction-progress"><i style={{width:Math.max(0,Math.min(100,generation.progress||0))+"%"}}/></div>
          {generation.thumbnail_url&&<img className="reconstruction-thumbnail" src={generation.thumbnail_url} alt="Generated 3D character preview"/>}
          {generation.asset_url&&<a className="primary-button reconstruction-download" href={apiBase+generation.asset_url} target="_blank" rel="noreferrer"><Download size={15}/> Open generated GLB</a>}
          {generation.task_error&&<div className="engine-error">{generation.task_error}</div>}
          <button className="outline-button" type="button" onClick={refresh} disabled={busy||["succeeded","failed","canceled"].includes(generation.status)}><RefreshCw size={14}/>{busy?"Checking...":"Refresh generation status"}</button>
          <p className="story-note">Provider task: {generation.provider_task_id}</p>
          <p className="story-note">A generated mesh is not automatically rigged. Hifield's rigging, skin-weight refinement, facial controls and animation integration remain separate steps.</p>
        </div>:<div className="story-placeholder compact"><div className="placeholder-mark"><Box size={24}/></div><p>Submit a character reference to start a neural 3D generation task.</p><span>NO 3D GENERATION YET</span></div>}
        {brief&&<details className="reconstruction-brief"><summary>View reconstruction brief & quality requirements</summary><pre>{JSON.stringify(brief,null,2)}</pre></details>}
      </div>
    </div>
  </section>;
}
