import React,{useState} from "react";

export default function FilmPipelineConsole({request}){
  const [planId,setPlanId]=useState("");
  const [readiness,setReadiness]=useState(null);
  const [character,setCharacter]=useState("Narrator");
  const [voice,setVoice]=useState("alloy");
  const [dialogue,setDialogue]=useState("");
  const [start,setStart]=useState(0);
  const [duration,setDuration]=useState("");
  const [musicJson,setMusicJson]=useState("[]");
  const [result,setResult]=useState(null);
  const [renderStatus,setRenderStatus]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");

  async function run(action){
    if(!planId.trim()){setError("Enter a production plan ID.");return;}
    setBusy(true);setError("");setNotice("");
    try{
      if(action==="readiness"){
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
      }else if(action==="assemble"){
        const music=JSON.parse(musicJson||"[]");
        if(!Array.isArray(music))throw new Error("Music assets must be a JSON array.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/assemble",{method:"POST",body:JSON.stringify({title:"Hifield Film",music_assets:music,render:true})});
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
      <div className="eyebrow">PLAN-TO-FILM PIPELINE</div><h3>Complete a production plan</h3>
      <p>Enter the plan ID returned by the Intelligent Production Orchestrator. Hifield will inspect generated shots, add dialogue you provide, and assemble a renderable film.</p>
      <label className="pcc-pipeline-label">PRODUCTION PLAN ID<input value={planId} onChange={e=>setPlanId(e.target.value)} placeholder="Paste plan_id from orchestration"/></label>
      <div className="pcc-pipeline-actions"><button className="outline-button" disabled={busy} onClick={()=>run("readiness")}>Check readiness</button><button className="primary-button" disabled={busy} onClick={()=>run("assemble")}>Assemble & render <span>↗</span></button></div>
      {readiness&&<div className="pcc-status"><span>Shots completed <b>{readiness.completed_shots}/{readiness.expected_shots}</b></span><span>Missing shots <b>{readiness.missing_shots?.length||0}</b></span><span>Dialogue assets <b>{readiness.dialogue_assets??0}</b></span><span>Next action <b>{readiness.next_action}</b></span></div>}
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
      <div className="eyebrow">MUSIC & SOUND</div><h3>Attach music assets</h3>
      <label className="pcc-pipeline-label">MUSIC ASSETS JSON<textarea rows="4" value={musicJson} onChange={e=>setMusicJson(e.target.value)} /></label>
      <p className="story-note">Provide an array of existing local assets, e.g. [{"url":"/media/audio/music.mp3","start":0,"duration":120,"volume":30,"fade_in":2,"fade_out":4}]. Hifield does not claim to generate music yet.</p>
    </div>
    {(result||renderStatus)&&<div className="panel pcc-panel"><div className="eyebrow">ASSEMBLY RESULT</div><h3>{renderStatus?.status||result?.execution_state||"Ready"}</h3>{result?.render?.job_id&&<><p className="story-note">Render job: {result.render.job_id}</p><button className="outline-button" disabled={busy} onClick={()=>run("poll")}>Refresh render status</button></>}{renderStatus?.output_url&&<p><a href={apiBaseSafe(renderStatus.output_url)} target="_blank" rel="noreferrer">Open rendered film</a></p>}</div>}
    {error&&<div className="engine-error">{error}</div>}{notice&&<div className="pcc-result">{notice}</div>}
  </div>;
}
function apiBaseSafe(path){return path;}
