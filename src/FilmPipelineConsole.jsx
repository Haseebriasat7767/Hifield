import React,{useState} from "react";

export default function FilmPipelineConsole({request,apiBase}){
  const [planId,setPlanId]=useState("");
  const [filmTitle,setFilmTitle]=useState("Untitled Hifield Film");
  const [sceneId,setSceneId]=useState("scene-01");
  const [sceneText,setSceneText]=useState("");
  const [visualStyle,setVisualStyle]=useState("cinematic naturalism");
  const [runtime,setRuntime]=useState(120);
  const [readiness,setReadiness]=useState(null);
  const [character,setCharacter]=useState("Narrator");
  const [voice,setVoice]=useState("alloy");
  const [dialogue,setDialogue]=useState("");
  const [start,setStart]=useState(0);
  const [duration,setDuration]=useState("");
  const [musicJson,setMusicJson]=useState("[]");
  const [referencesJson,setReferencesJson]=useState("[]");
  const [continuityReview,setContinuityReview]=useState(null);
  const [ackFlags,setAckFlags]=useState(false);
  const [result,setResult]=useState(null);
  const [renderStatus,setRenderStatus]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");

  async function run(action){
    if(action!=="create"&&!planId.trim()){setError("Enter a production plan ID.");return;}
    setBusy(true);setError("");setNotice("");
    try{
      if(action==="create"){
        if(sceneText.trim().length<20)throw new Error("Describe the scene in at least 20 characters.");
        const data=await request("/pipeline/orchestrate",{method:"POST",body:JSON.stringify({title:filmTitle,visual_style:visualStyle,target_runtime_seconds:Number(runtime)||120,scenes:[{scene_id:sceneId,scene_text:sceneText}]})});
        setPlanId(data.plan_id);setResult(data);setReadiness(null);setNotice("Production plan created and shot jobs queued. Start the Hifield worker to generate footage.");
      }else if(action==="readiness"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/readiness");
        setReadiness(data);setNotice("Production readiness refreshed.");
      }else if(action==="dialogue"){
        if(!dialogue.trim())throw new Error("Enter dialogue text first.");
        const line={text:dialogue,character,voice,start:Number(start)||0};
        if(duration!=="")line.duration=Number(duration);
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/dialogue",{method:"POST",body:JSON.stringify({lines:[line]})});
        setNotice("Dialogue voice generated and saved to this plan.");setDialogue("");
        const current=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/readiness");
        setReadiness(current);setResult(data);
      }else if(action==="saveReferences"){
        const references=JSON.parse(referencesJson||"[]");
        if(!Array.isArray(references)||!references.length)throw new Error("Add at least one canonical reference.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/identity-references",{method:"POST",body:JSON.stringify({references})});
        setContinuityReview(null);setNotice(data.references_saved+" canonical identity references saved. Previous approvals were reset.");
      }else if(action==="saveMusic"){
        const assets=JSON.parse(musicJson||"[]");
        if(!Array.isArray(assets)||!assets.length)throw new Error("Add at least one music asset.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/music-assets",{method:"POST",body:JSON.stringify({assets})});
        setNotice(data.saved+" music assets saved to this plan.");
        const current=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/readiness");
        setReadiness(current);
      }else if(action==="continuity"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/continuity-review",{method:"POST"});
        setContinuityReview(data);setAckFlags(false);setNotice("Continuity scan completed. Human approval is required before assembly.");
      }else if(action==="approve"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/continuity-review/approve",{method:"POST",body:JSON.stringify({acknowledge_flags:ackFlags,note:"Reviewed continuity report and accepted the production release decision."})});
        setContinuityReview({...continuityReview,status:data.status});setNotice("Continuity review approved. Film assembly is now unlocked.");
      }else if(action==="assemble"){
        const music=JSON.parse(musicJson||"[]");
        if(!Array.isArray(music))throw new Error("Music assets must be a JSON array.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/assemble",{method:"POST",body:JSON.stringify({title:filmTitle,music_assets:[],render:true})});
        setResult(data);setRenderStatus(data.render||null);setNotice("Film assembly created and render queued.");
      }else if(action==="poll"){
        if(!result?.render?.job_id)throw new Error("No render job is attached to this session yet.");
        const data=await request("/pipeline/renders/"+encodeURIComponent(result.render.job_id));
        setRenderStatus(data);setNotice("Render status refreshed.");
      }
    }catch(e){setError(e instanceof SyntaxError?"Music assets must be valid JSON.":e.message||"Pipeline action failed.");}
    finally{setBusy(false);}
  }

  return <div className="pcc-pipeline">
    <div className="panel pcc-panel">
      <div className="eyebrow">INTELLIGENT PRODUCTION ORCHESTRATOR</div><h3>Create a film plan</h3>
      <label className="pcc-pipeline-label">FILM TITLE<input value={filmTitle} onChange={e=>setFilmTitle(e.target.value)}/></label>
      <div className="pcc-pipeline-grid">
        <label className="pcc-pipeline-label">SCENE ID<input value={sceneId} onChange={e=>setSceneId(e.target.value)}/></label>
        <label className="pcc-pipeline-label">VISUAL STYLE<input value={visualStyle} onChange={e=>setVisualStyle(e.target.value)}/></label>
        <label className="pcc-pipeline-label">TARGET RUNTIME (SECONDS)<input type="number" min="10" max="14400" value={runtime} onChange={e=>setRuntime(e.target.value)}/></label>
      </div>
      <label className="pcc-pipeline-label">SCENE DESCRIPTION<textarea rows="5" value={sceneText} onChange={e=>setSceneText(e.target.value)} placeholder="Describe the scene, characters, action, location and dramatic purpose…"/></label>
      <button className="primary-button" disabled={busy||sceneText.trim().length<20} onClick={()=>run("create")}>Create plan & queue shots</button>
      <p className="story-note">The planner creates shot prompts and queues video jobs. It does not generate footage until the autonomous worker is running.</p>
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">PLAN-TO-FILM PIPELINE</div><h3>Complete a production plan</h3>
      <p>Enter the plan ID returned by the Intelligent Production Orchestrator. Hifield will inspect generated shots, add dialogue you provide, and assemble a renderable film.</p>
      <label className="pcc-pipeline-label">PRODUCTION PLAN ID<input value={planId} onChange={e=>setPlanId(e.target.value)} placeholder="Paste plan_id from orchestration"/></label>
      <div className="pcc-pipeline-actions"><button className="outline-button" disabled={busy} onClick={()=>run("readiness")}>Check readiness</button><button className="primary-button" disabled={busy} onClick={()=>run("assemble")}>Assemble & render <span>↗</span></button></div>
      {readiness&&<div className="pcc-status"><span>Shots completed <b>{readiness.completed_shots}/{readiness.expected_shots}</b></span><span>Missing shots <b>{readiness.missing_shots?.length||0}</b></span><span>Dialogue assets <b>{readiness.dialogue_assets??0}</b></span><span>Identity refs <b>{readiness.identity_references??0}</b></span><span>Continuity <b>{readiness.continuity_review||"not_run"}</b></span><span>Next action <b>{readiness.next_action}</b></span></div>}
      {readiness?.missing_shots?.length>0&&<p className="story-note">Waiting for: {readiness.missing_shots.join(", ")}</p>}
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">VOICE PERFORMANCE</div><h3>Generate dialogue</h3>
      <div className="pcc-pipeline-grid">
        <label className="pcc-pipeline-label">CHARACTER<input value={character} onChange={e=>setCharacter(e.target.value)}/></label>
        <label className="pcc-pipeline-label">VOICE<input value={voice} onChange={e=>setVoice(e.target.value)}/></label>
        <label className="pcc-pipeline-label">START TIME (SECONDS)<input type="number" min="0" step="0.1" value={start} onChange={e=>setStart(e.target.value)}/></label>
        <label className="pcc-pipeline-label">DURATION (OPTIONAL)<input type="number" min="0.1" step="0.1" value={duration} onChange={e=>setDuration(e.target.value)} placeholder="Estimate from words"/></label>
      </div>
      <label className="pcc-pipeline-label">DIALOGUE TEXT<textarea rows="4" value={dialogue} onChange={e=>setDialogue(e.target.value)} placeholder="Enter the exact line to be spoken…"/></label>
      <button className="primary-button" disabled={busy||!dialogue.trim()} onClick={()=>run("dialogue")}>Generate & save voice take</button>
      <p className="story-note">Speech is generated from the text you enter. Start and duration are editable estimates; review timing and lip-sync before export.</p>
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">CONTINUITY RELEASE GATE</div><h3>Verify character identity before export</h3>
      <label className="pcc-pipeline-label">CANONICAL REFERENCES JSON<textarea rows="5" value={referencesJson} onChange={e=>setReferencesJson(e.target.value)} placeholder="Add JSON references using local /media/ image URLs"/></label>
      <p className="story-note">Save at least one canonical character or prop reference. Example: [{"name":"Maya","entity_type":"character","reference_image_url":"/media/images/maya.png","description":"Red coat, short dark hair","visual_attributes":{}}]. Updating references resets previous approval.</p>
      <div className="pcc-pipeline-actions"><button className="outline-button" disabled={busy} onClick={()=>run("saveReferences")}>Save references</button><button className="outline-button" disabled={busy} onClick={()=>run("continuity")}>Run continuity scan</button></div>
      {continuityReview&&<div className="pcc-status"><span>Review status <b>{continuityReview.status}</b></span><span>Shots checked <b>{continuityReview.shots_reviewed}</b></span><span>Flags <b>{continuityReview.flagged_comparisons}</b></span></div>}
      {continuityReview?.status==="awaiting_human_approval"&&<><label className="pcc-pipeline-label"><input type="checkbox" checked={ackFlags} onChange={e=>setAckFlags(e.target.checked)}/> I reviewed and acknowledge the flagged comparisons.</label><button className="primary-button" disabled={busy||(continuityReview.flagged_comparisons>0&&!ackFlags)} onClick={()=>run("approve")}>Approve continuity for assembly</button></>}
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">MUSIC & SOUND</div><h3>Attach music assets</h3>
      <label className="pcc-pipeline-label">MUSIC ASSETS JSON<textarea rows="4" value={musicJson} onChange={e=>setMusicJson(e.target.value)} /></label>
      <p className="story-note">Provide an array of existing local /media/ assets with start, duration, volume, fade_in and fade_out fields. Hifield stores and mixes them; it does not yet compose new music.</p><button className="outline-button" disabled={busy} onClick={()=>run("saveMusic")}>Save music assets to plan</button>
    </div>
    {(result||renderStatus)&&<div className="panel pcc-panel"><div className="eyebrow">ASSEMBLY RESULT</div><h3>{renderStatus?.status||result?.execution_state||"Ready"}</h3>{result?.render?.job_id&&<><p className="story-note">Render job: {result.render.job_id}</p><button className="outline-button" disabled={busy} onClick={()=>run("poll")}>Refresh render status</button></>}{renderStatus?.output_url&&<p><a href={apiBase+renderStatus.output_url} target="_blank" rel="noreferrer">Open rendered film</a></p>}</div>}
    {error&&<div className="engine-error">{error}</div>}{notice&&<div className="pcc-result">{notice}</div>}
  </div>;
}
