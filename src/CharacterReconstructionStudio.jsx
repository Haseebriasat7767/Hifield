import React,{useMemo,useState} from "react";
import {Box,Check,Download,ExternalLink,RefreshCw,Sparkles,TriangleAlert,WandSparkles} from "lucide-react";
import CharacterModelViewer from "./CharacterModelViewer.jsx";
import "./CharacterReconstructionStudio.css";

const FACIAL_PRESETS={neutral:{},smile:{jaw_open:0.04,mouth_wide:0.16,smile:0.8,cheek_raise:0.45},anger:{jaw_tension:0.55,brow_furrow:0.75,eye_squint:0.4,lip_press:0.35},sadness:{frown:0.7,brow_raise:0.3,mouth_closed:0.3,eye_squint:0.2},surprise:{jaw_open:0.75,eye_wide:0.8,brow_raise:0.75,mouth_round:0.5},speech:{jaw_open:0.42,mouth_wide:0.35,mouth_round:0.22}};
export default function CharacterReconstructionStudio({apiBase,onStageAsset}){
  const [name,setName]=useState("");
  const [referenceUrls,setReferenceUrls]=useState({front:"",left:"",right:"",back:""});
  const [identity,setIdentity]=useState('{"hair":"","costume":"","distinctive_features":""}');
  const [brief,setBrief]=useState(null);
  const [generation,setGeneration]=useState(null);
  const [rigging,setRigging]=useState(null);
  const [previewUrl,setPreviewUrl]=useState("");
  const [compatibility,setCompatibility]=useState(null);
  const [facialPreset,setFacialPreset]=useState("neutral");
  const [facialIntensity,setFacialIntensity]=useState(1);
  const [facialProfileSaved,setFacialProfileSaved]=useState(false);
  const [retargetResult,setRetargetResult]=useState(null);
  const [choreographyJson,setChoreographyJson]=useState(JSON.stringify({format:"hifield_multi_character_choreography_v1",choreography_id:"paste-your-choreography-id",fps:24,actors:[{character_name:"Character",duration_seconds:1,keyframes:[{frame:0,time_seconds:0,root_translation:[0,0,0],root_rotation_euler:[0,0,0],bone_rotation_euler:{}}]}]},null,2));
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
    e.preventDefault();setBusy(true);setError("");setNotice("");setGeneration(null);setRigging(null);setPreviewUrl("");setCompatibility(null);setRetargetResult(null);
    try{
      const references=Object.entries(referenceUrls).filter(([,url])=>url.trim()).map(([view,url])=>({image_url:url.trim(),view,is_primary:view==="front"}));
      if(!references.length)throw new Error("Add at least one public image URL.");
      const identityProfile={stable_traits:JSON.parse(identity||"{}")};
      const created=await request("/characters/reconstruction/brief",{method:"POST",body:JSON.stringify({character_name:name,references,identity_profile:identityProfile,target:"rigged_glb",style:"cinematic_stylized"})});
      setBrief(created);
      const multi=references.length>1;
      const submitted=await request("/characters/reconstruction/briefs/"+encodeURIComponent(created.brief_id)+"/generate",{method:"POST",body:JSON.stringify({ai_model:"meshy-7.5",texture_model:"meshy-7",pose_mode:"t-pose",multi_view:true})});
      setGeneration(submitted);
      setNotice((multi?"Multi-view ":"Single-view ")+"3D generation submitted. Refresh status while Meshy processes the model.");
    }catch(err){setError(err.message)}
    finally{setBusy(false)}
  };
  const refresh=async()=>{
    if(!generation?.generation_id)return;
    setBusy(true);setError("");
    try{const latest=await request("/characters/reconstruction/generations/"+encodeURIComponent(generation.generation_id));setGeneration(latest);if(latest.status==="succeeded"&&!previewUrl)setPreviewUrl(latest.asset_url||"");setNotice(latest.status==="succeeded"?"3D mesh generated and saved. You can now submit the separate rigging stage.":latest.status==="failed"?"Provider generation failed. Review the error below.":"Generation is "+latest.status+" ("+(latest.progress||0)+"%).")}
    catch(err){setError(err.message)}finally{setBusy(false)}
  };
  const startRigging=async()=>{
    if(!generation?.generation_id)return;
    setBusy(true);setError("");setNotice("");
    try{const result=await request("/characters/reconstruction/generations/"+encodeURIComponent(generation.generation_id)+"/rig",{method:"POST",body:JSON.stringify({height_meters:1.7,skeleton_template:"mixamo",include_fingers:false})});setRigging(result);setNotice("Humanoid rigging task submitted. This is a separate provider-credit operation.")}
    catch(err){setError(err.message)}finally{setBusy(false)}
  };
  const inspectCompatibility=async()=>{
    if(!rigging?.rigging_id)return;
    setBusy(true);setError("");setNotice("");
    try{const result=await request("/characters/reconstruction/riggings/"+encodeURIComponent(rigging.rigging_id)+"/compatibility",{method:"POST"});setCompatibility(result);setNotice("Rig inspection complete: "+result.coverage_percent+"% required-bone coverage ("+result.status+").")}
    catch(err){setError(err.message)}finally{setBusy(false)}
  };
  const retargetChoreography=async()=>{
    if(!rigging?.rigging_id)return;
    setBusy(true);setError("");setNotice("");
    try{const choreography=JSON.parse(choreographyJson);if(choreography.actors?.length===1)choreography.actors[0].character_name=generation?.character_name||name;const result=await request("/characters/reconstruction/riggings/"+encodeURIComponent(rigging.rigging_id)+"/retarget",{method:"POST",body:JSON.stringify({choreography,character_name:generation?.character_name||name})});setRetargetResult(result);onStageAsset?.(current=>({...current,characterName:generation?.character_name||name,retarget:result}));setNotice("Mapped "+result.frame_count+" animation keyframes to the character rig. Blender deformation validation is still required.")}
    catch(err){setError(err.message)}finally{setBusy(false)}
  };
  const refreshRigging=async()=>{
    if(!rigging?.rigging_id)return;
    setBusy(true);setError("");
    try{const latest=await request("/characters/reconstruction/riggings/"+encodeURIComponent(rigging.rigging_id));setRigging(latest);if(latest.status==="succeeded"&&latest.rigged_asset_url)setPreviewUrl(latest.rigged_asset_url);onStageAsset?.({characterName:generation?.character_name||name,modelUrl:apiBase+latest.rigged_asset_url,retarget:null});setNotice(latest.status==="succeeded"?"Rigged character and available motion previews saved to Hifield.":"Rigging is "+latest.status+" ("+(latest.progress||0)+"%).")}
    catch(err){setError(err.message)}finally{setBusy(false)}
  };
  return <section className="reconstruction-workspace">
    <div className="story-intro"><div><div className="eyebrow">NEURAL CHARACTER LAB / MULTI-VIEW + RIGGING</div><h2>Build a character from multiple angles.</h2><p>Fuse front, side and back references into one textured model, then explicitly submit a separate humanoid rigging task.</p></div><div className="story-orb"><Box size={32}/></div></div>
    {!token&&<div className="reconstruction-alert"><TriangleAlert size={17}/> Sign in through Production Control Center first. These endpoints require an authenticated account.</div>}
    <div className="reconstruction-grid">
      <form className="story-form" onSubmit={create}>
        <div className="story-form-heading"><span>CHARACTER REFERENCES</span><span className="draft-pill">MESHY API V2</span></div>
        <label>CHARACTER NAME<input required minLength={1} maxLength={120} value={name} onChange={e=>setName(e.target.value)} placeholder="e.g. Maya Voss"/></label>
        {Object.entries({front:"FRONT VIEW (RECOMMENDED)",left:"LEFT SIDE VIEW",right:"RIGHT SIDE VIEW",back:"BACK VIEW"}).map(([view,label])=><label key={view}>{label}<input type="url" value={referenceUrls[view]} onChange={e=>setReferenceUrls(prev=>({...prev,[view]:e.target.value}))} placeholder="https://your-domain.com/media/character.png"/></label>)}
        <label>IDENTITY LOCKS (JSON)<textarea rows={4} value={identity} onChange={e=>setIdentity(e.target.value)}/></label>
        <button className="primary-button story-submit" type="submit" disabled={busy||!token}><Sparkles size={16}/>{busy?"Submitting...":"Generate 3D character"} <ExternalLink size={14}/></button>
        <p className="story-note">Two to four views use Meshy's multi-image fusion (front first). One view uses the single-image route. References must be publicly reachable HTTPS images. Multi-image generation and rigging may each consume separate provider credits.</p>
        {error&&<div className="engine-error">{error}</div>}
        {notice&&<div className="reconstruction-notice"><Check size={15}/>{notice}</div>}
      </form>
      <div className="reconstruction-results">
        <div className="story-preview-top"><div><div className="eyebrow">GENERATION + RIG MONITOR</div><h3>{generation?.character_name||name||"3D character output"}</h3></div><span className="preview-number">{generation?String(generation.progress||0).padStart(3,"0")+"%":"—"}</span></div>
        {generation?<div className="reconstruction-output">
          <div className="reconstruction-status"><span className={"reconstruction-dot "+generation.status}/><b>{(generation.status||"queued").replaceAll("_"," ").toUpperCase()}</b><span>{generation.provider||"meshy"} · {generation.model||"3D model"} · {generation.reference_image_count||1} view(s)</span></div>
          <div className="reconstruction-progress"><i style={{width:Math.max(0,Math.min(100,generation.progress||0))+"%"}}/></div>
          {generation.thumbnail_url&&<img className="reconstruction-thumbnail" src={generation.thumbnail_url} alt="Generated 3D character preview"/>}
          {generation.asset_url&&<a className="primary-button reconstruction-download" href={apiBase+generation.asset_url} target="_blank" rel="noreferrer"><Download size={15}/> Open original GLB</a>}
          {generation.task_error&&<div className="engine-error">{generation.task_error}</div>}
          <button className="outline-button" type="button" onClick={refresh} disabled={busy||["succeeded","failed","canceled"].includes(generation.status)}><RefreshCw size={14}/>{busy?"Checking...":"Refresh mesh status"}</button>
          {generation.status==="succeeded"&&!rigging&&<button className="primary-button" type="button" onClick={startRigging} disabled={busy}><WandSparkles size={15}/> Submit humanoid rigging</button>}
          {rigging&&<div className="reconstruction-output">
            <div className="reconstruction-status"><span className={"reconstruction-dot "+rigging.status}/><b>RIG: {(rigging.status||"queued").replaceAll("_"," ").toUpperCase()}</b><span>{rigging.skeleton_template||"mixamo"}</span></div>
            <div className="reconstruction-progress"><i style={{width:Math.max(0,Math.min(100,rigging.progress||0))+"%"}}/></div>
            {rigging.rigged_asset_url&&<a className="primary-button reconstruction-download" href={apiBase+rigging.rigged_asset_url} target="_blank" rel="noreferrer"><Download size={15}/> Open rigged GLB</a>}
            {rigging.walking_asset_url&&<a className="outline-button" href={apiBase+rigging.walking_asset_url} target="_blank" rel="noreferrer">Walking animation preview</a>}
            {rigging.running_asset_url&&<a className="outline-button" href={apiBase+rigging.running_asset_url} target="_blank" rel="noreferrer">Running animation preview</a>}
            {rigging.task_error&&<div className="engine-error">{rigging.task_error}</div>}
            {rigging.rigged_asset_url&&<div className="rig-integration-panel">
              <div className="eyebrow">DIGITAL ACTOR / RIG COMPATIBILITY</div>
              <p className="story-note">Inspect the saved GLB's skinned joints and map provider bone names to Hifield semantic controls.</p>
              <button className="outline-button" type="button" onClick={inspectCompatibility} disabled={busy}><RefreshCw size={14}/> Inspect skeleton compatibility</button>
              {compatibility&&<div className="rig-compatibility-result">
                <div className="reconstruction-status"><b>{compatibility.status?.toUpperCase()}</b><span>{compatibility.coverage_percent}% required-bone coverage · {compatibility.joint_count} joints</span></div>
                <div className="reconstruction-progress"><i style={{width:Math.max(0,Math.min(100,compatibility.coverage_percent||0))+"%"}}/></div>
                <p className="story-note">Mapped {Object.keys(compatibility.bone_map||{}).length} semantic controls. Missing: {(compatibility.missing_required_bones||[]).join(", ")||"none"}.</p>
                <details><summary>View provider bone mapping</summary><pre>{JSON.stringify(compatibility.bone_map,null,2)}</pre></details>
                {compatibility.facial_rig_calibration&&<div className="facial-rig-calibration">
                  <div className="eyebrow">FACIAL INTELLIGENCE / CHARACTER RIG CALIBRATION</div>
                  <div className="reconstruction-status"><b>{compatibility.facial_rig_calibration.status?.replaceAll("_"," ").toUpperCase()}</b><span>{compatibility.facial_rig_calibration.coverage_percent}% facial channel coverage · {compatibility.facial_rig_calibration.morph_target_count} morph targets</span></div>
                  <div className="reconstruction-progress"><i style={{width:Math.max(0,Math.min(100,compatibility.facial_rig_calibration.coverage_percent||0))+"%"}}/></div>
                  <p className="story-note">Mapped {compatibility.facial_rig_calibration.mapped_channel_count} controls. Missing: {(compatibility.facial_rig_calibration.missing_channels||[]).join(", ")||"none"}.</p>
                  {(compatibility.facial_rig_calibration.ambiguous_mappings||[]).length>0&&<p className="story-note">Review ambiguous matches: {compatibility.facial_rig_calibration.ambiguous_mappings.map(item=>item.channel).join(", ")}.</p>}
                  <details><summary>View per-channel morph mappings</summary><pre>{JSON.stringify(compatibility.facial_rig_calibration.mappings,null,2)}</pre></details>
                  <details><summary>View discovered morph target names</summary><pre>{JSON.stringify(compatibility.morph_target_names||[],null,2)}</pre></details>
                  <p className="story-note">Name-based calibration only. Validate each expression on the actual mesh in the Stage or Blender before approving this character profile.</p>
                </div>}
              </div>}
              <label>HIFIELD CHOREOGRAPHY JSON<textarea rows={9} value={choreographyJson} onChange={e=>setChoreographyJson(e.target.value)}/></label>
              <button className="primary-button" type="button" onClick={retargetChoreography} disabled={busy||!compatibility}><WandSparkles size={15}/> Retarget actor choreography</button>
              {retargetResult&&<div className="rig-compatibility-result">
                <p className="story-note">{retargetResult.frame_count} frames · {retargetResult.fps} FPS · {retargetResult.unmapped_animation_channels?.length||0} unmapped channels</p>
                <a className="primary-button reconstruction-download" href={apiBase+retargetResult.retarget_json_url} target="_blank" rel="noreferrer"><Download size={15}/> Download retarget JSON</a>
                <p className="story-note">Blender bridge: engine/tools/hifield_blender_retarget_glb.py</p>
                <p className="story-note">Run Blender in background with the rigged GLB and downloaded JSON. Inspect rest pose, joint axes and skin deformation before final use.</p>
              </div>}
            </div>}
            {!["succeeded","failed","canceled"].includes(rigging.status)&&<button className="outline-button" type="button" onClick={refreshRigging} disabled={busy}><RefreshCw size={14}/> Refresh rigging status</button>}
          </div>}
          {generation.asset_url&&<div className="character-preview-switch"><button type="button" className="outline-button" onClick={()=>setPreviewUrl(generation.asset_url)}>Original mesh</button>{rigging?.rigged_asset_url&&<button type="button" className="outline-button" onClick={()=>{setPreviewUrl(rigging.rigged_asset_url);onStageAsset?.({characterName:generation?.character_name||name,modelUrl:apiBase+rigging.rigged_asset_url,retarget:retargetResult});}}>Rigged character</button>}{rigging?.walking_asset_url&&<button type="button" className="outline-button" onClick={()=>setPreviewUrl(rigging.walking_asset_url)}>Walk cycle</button>}{rigging?.running_asset_url&&<button type="button" className="outline-button" onClick={()=>setPreviewUrl(rigging.running_asset_url)}>Run cycle</button>}</div>}
          {previewUrl&&<div className="facial-preview-workbench">
            <div className="eyebrow">LIVE FACIAL PERFORMANCE / EXPRESSION CALIBRATION</div>
            <p className="story-note">Preview available facial morphs. Unsupported controls remain unchanged.</p>
            <label>EXPRESSION PRESET<select value={facialPreset} onChange={e=>{setFacialPreset(e.target.value);setFacialProfileSaved(false);}}>{Object.keys(FACIAL_PRESETS).map(key=><option key={key} value={key}>{key.toUpperCase()}</option>)}</select></label>
            <label>EXPRESSION INTENSITY · {Math.round(facialIntensity*100)}%<input type="range" min="0" max="1.5" step="0.05" value={facialIntensity} onChange={e=>{setFacialIntensity(Number(e.target.value));setFacialProfileSaved(false);}}/></label>
            <div className="character-preview-switch">
              <button type="button" className="outline-button" onClick={()=>{
                const channels=Object.fromEntries(Object.entries(FACIAL_PRESETS[facialPreset]||{}).map(([key,value])=>[key,Math.max(0,Math.min(1,value*facialIntensity))]));
                onStageAsset?.({characterName:generation?.character_name||name,modelUrl:apiBase+(rigging?.rigged_asset_url||previewUrl),retarget:retargetResult,facialPreview:{preset:facialPreset,intensity:facialIntensity,channels}});
                setNotice("Expression applied to the Digital Actor Stage.");setFacialProfileSaved(false);
              }}>Apply expression to 3D Stage</button>
              <button type="button" className="primary-button" onClick={()=>{
                const characterName=generation?.character_name||name;
                const profile={format:"hifield_facial_profile_v1",character_name:characterName,preset:facialPreset,intensity:facialIntensity,channels:Object.fromEntries(Object.entries(FACIAL_PRESETS[facialPreset]||{}).map(([key,value])=>[key,Math.max(0,Math.min(1,value*facialIntensity))])),approved_by_user:true,saved_at:new Date().toISOString()};
                localStorage.setItem("hifield-facial-profile-"+characterName,JSON.stringify(profile));
                onStageAsset?.({characterName,modelUrl:apiBase+(rigging?.rigged_asset_url||previewUrl),retarget:retargetResult,facialPreview:profile});
                setFacialProfileSaved(true);setNotice("Facial profile saved in this browser and applied to the Digital Actor Stage.");
              }}>Save approved character profile</button>
              <button type="button" className="outline-button" onClick={()=>{
                const characterName=generation?.character_name||name;const saved=localStorage.getItem("hifield-facial-profile-"+characterName);
                if(!saved){setNotice("No saved profile for this character in this browser.");return;}
                try{const profile=JSON.parse(saved);setFacialPreset(profile.preset||"neutral");setFacialIntensity(Number(profile.intensity)||1);onStageAsset?.({characterName,modelUrl:apiBase+(rigging?.rigged_asset_url||previewUrl),retarget:retargetResult,facialPreview:profile});setFacialProfileSaved(true);setNotice("Saved profile restored to the Digital Actor Stage.");}catch{setError("Saved facial profile is invalid.");}
              }}>Load saved profile</button>
            </div>
            {facialProfileSaved&&<div className="reconstruction-notice"><Check size={15}/> Approved profile saved locally for {generation?.character_name||name}.</div>}
          </div>}
          {previewUrl&&<CharacterModelViewer modelUrl={apiBase+previewUrl} label="Interactive 3D character preview" facialPreview={{channels:Object.fromEntries(Object.entries(FACIAL_PRESETS[facialPreset]||{}).map(([key,value])=>[key,Math.max(0,Math.min(1,value*facialIntensity))]))}}/>}
          <p className="story-note">Mesh task: {generation.provider_task_id}</p>
          <p className="story-note">Rigging is separate from geometry generation. The rigged GLB is stored alongside—not over—the original mesh. Face blendshapes and production facial controls are not guaranteed by this provider rig.</p>
        </div>:<div className="story-placeholder compact"><div className="placeholder-mark"><Box size={24}/></div><p>Add one or more views and submit a reconstruction task.</p><span>NO 3D GENERATION YET</span></div>}
        {brief&&<details className="reconstruction-brief"><summary>View reconstruction brief & quality requirements</summary><pre>{JSON.stringify(brief,null,2)}</pre></details>}
      </div>
    </div>
  </section>;
}
