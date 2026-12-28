import React,{useState} from "react";

const stages=["Screenplay package","Character bible","World bible","Scene breakdown","Shot planning and generation queue"];

export default function AutonomousFilmCreator({request,studioRequest,projectId}){
  const [title,setTitle]=useState("Untitled Hifield Film");
  const [premise,setPremise]=useState("");
  const [genre,setGenre]=useState("Science fiction");
  const [language,setLanguage]=useState("English");
  const [format,setFormat]=useState("Feature film");
  const [tone,setTone]=useState("Cinematic, emotionally engaging");
  const [runtime,setRuntime]=useState(10);
  const [visualStyle,setVisualStyle]=useState("cinematic naturalism");
  const [busy,setBusy]=useState(false);
  const [stage,setStage]=useState("");
  const [completed,setCompleted]=useState([]);
  const [error,setError]=useState("");
  const [result,setResult]=useState(null);
  const [readiness,setReadiness]=useState(null);
  const [refreshing,setRefreshing]=useState(false);

  async function createFilm(){
    if(premise.trim().length<10){setError("Describe your film idea in at least 10 characters.");return;}
    setBusy(true);setError("");setResult(null);setCompleted([]);
    const brief={premise:premise.trim(),genre,format,tone,target_audience:"General audience",language,duration_minutes:Number(runtime),creative_constraints:["Create original material.","Maintain character, world and timeline continuity.","Do not invent generated media or claim a render is complete."]};
    try{
      setStage(stages[0]);
      const story=await studioRequest("/api/v1/story/package",{premise:brief.premise,genre,format,tone,target_audience:brief.target_audience,language,duration_minutes:brief.duration_minutes,creative_constraints:brief.creative_constraints,include_screenplay_sample:true});
      setCompleted(v=>[...v,stages[0]]);
      const context={story_package:story.content||story,film_title:title,visual_style:visualStyle,target_runtime_minutes:Number(runtime)};
      setStage(stages[1]);
      const [characters,world]=await Promise.all([
        studioRequest("/api/v1/studio/run",{task:"character_bible",brief,context}),
        studioRequest("/api/v1/studio/run",{task:"world_bible",brief,context})
      ]);
      context.character_bible=characters.content||characters;
      context.world_bible=world.content||world;
      setCompleted(v=>[...v,stages[1],stages[2]]);
      setStage(stages[3]);
      const sceneResult=await studioRequest("/api/v1/studio/run",{task:"scene_breakdown",brief,context});
      const sceneData=sceneResult.content||sceneResult;
      const generatedScenes=Array.isArray(sceneData.scenes)?sceneData.scenes:[];
      if(!generatedScenes.length)throw new Error("The AI scene planner did not return any scenes. Please try again.");
      const scenes=generatedScenes.slice(0,20).map((scene,index)=>{
        const sceneText=[scene.slugline,scene.purpose,scene.action_summary,scene.conflict,scene.emotional_turn,scene.entry_state,scene.exit_state,(scene.continuity_notes||[]).join("; ")].filter(Boolean).join("\n");
        return {scene_id:"scene-"+String(index+1).padStart(2,"0"),scene_text:sceneText.length>=20?sceneText:("Scene "+(index+1)+": "+sceneText+" Develop this dramatic sequence."),characters:Array.isArray(scene.characters)?scene.characters:[],location:scene.location||""};
      });
      setCompleted(v=>[...v,stages[3]]);
      setStage(stages[4]);
      const queued=await request("/pipeline/orchestrate",{method:"POST",body:JSON.stringify({
        title,project_id:projectId||null,brief,visual_style:visualStyle,target_runtime_seconds:Number(runtime)*60,scenes,
        character_bible:context.character_bible,world_bible:context.world_bible
      })});
      setCompleted(v=>[...v,stages[4]]);
      setResult({story:context.story_package,characters:context.character_bible,world:context.world_bible,scenes:sceneData,production:queued});
      try{const report=await request("/pipeline/plans/"+encodeURIComponent(queued.plan_id)+"/readiness");setReadiness(report);}catch{setReadiness(null);}
      setStage("Pre-production complete. Shot jobs queued.");
    }catch(e){setError(e.message||"Automatic film creation failed.");setStage("Paused — fix the reported issue and retry.");}
    finally{setBusy(false);}
  }

  async function refreshReadiness(){if(!result?.production?.plan_id)return;setRefreshing(true);try{const report=await request("/pipeline/plans/"+encodeURIComponent(result.production.plan_id)+"/readiness");setReadiness(report);}catch(e){setError(e.message||"Could not refresh production status.");}finally{setRefreshing(false);}}

  return <section className="panel pcc-panel" style={{marginBottom:18}}>
    <div className="eyebrow">HIFIELD AUTONOMOUS STUDIO · PHASE C</div>
    <h3>Create your film from one idea</h3>
    <p className="story-note">Give Hifield the idea. AI develops the story, cast, world and scenes, then builds the shot plan and queues available video-generation jobs automatically. {projectId?"The plan will be attached to the selected project.":"No project is selected; the plan will be saved to your account only."}</p>
    <label className="pcc-pipeline-label">FILM TITLE<input value={title} onChange={e=>setTitle(e.target.value)} disabled={busy}/></label>
    <label className="pcc-pipeline-label">YOUR FILM IDEA<textarea rows="4" value={premise} onChange={e=>setPremise(e.target.value)} disabled={busy} placeholder="Describe the story idea, main character, conflict or world. Hifield will develop the rest…"/></label>
    <div className="pcc-pipeline-grid">
      <label className="pcc-pipeline-label">GENRE<select value={genre} onChange={e=>setGenre(e.target.value)} disabled={busy}>{["Science fiction","Action","Adventure","Drama","Thriller","Fantasy","Horror","Romance","Comedy","Documentary"].map(x=><option key={x}>{x}</option>)}</select></label>
      <label className="pcc-pipeline-label">FORMAT<select value={format} onChange={e=>setFormat(e.target.value)} disabled={busy}>{["Feature film","Short film","Series pilot","Mini-series"].map(x=><option key={x}>{x}</option>)}</select></label>
      <label className="pcc-pipeline-label">LENGTH (MINUTES)<input type="number" min="1" max="300" value={runtime} onChange={e=>setRuntime(e.target.value)} disabled={busy}/></label>
      <label className="pcc-pipeline-label">LANGUAGE<input value={language} onChange={e=>setLanguage(e.target.value)} disabled={busy}/></label>
      <label className="pcc-pipeline-label">TONE<input value={tone} onChange={e=>setTone(e.target.value)} disabled={busy}/></label>
      <label className="pcc-pipeline-label">VISUAL STYLE<input value={visualStyle} onChange={e=>setVisualStyle(e.target.value)} disabled={busy}/></label>
    </div>
    <button className="primary-button" disabled={busy||premise.trim().length<10} onClick={createFilm}>{busy?"Hifield is producing…":"Create film automatically"}</button>
    {busy&&<div className="pcc-status"><b>{stage}</b><span>{completed.length} / {stages.length} stages completed</span>{stages.map((item,i)=><span key={item}>{completed.includes(item)?"✓":"○"} {item}</span>)}</div>}
    {error&&<p className="story-note" role="alert">{error}</p>}
    {stage&&!busy&&!error&&<p className="story-note">{stage}</p>}
    {result&&<div className="pcc-status"><b>Production plan: {result.production.plan_id}</b><button type="button" className="secondary-button" onClick={refreshReadiness} disabled={refreshing}>{refreshing?"Checking…":"Refresh production status"}</button>{readiness&&<><span>Shots complete: {(readiness.completed_shots??0)+" / "+(readiness.expected_shots??0)}</span><span>Shots queued/running: {(readiness.job_counts?.queued??0)+(readiness.job_counts?.running??0)}</span><span>Readiness: {readiness.ready?"Ready for review":"In progress / awaiting media"}</span></>}<span>Scenes: {result.production.plan?.summary?.scene_count??result.scenes.scenes?.length??0}</span><span>Shot jobs queued: {result.production.queue?.length??0}</span><span>Execution: {result.production.execution_state}</span><span>Video provider configured: {result.production.video_route?.configured?"Yes":"No — footage generation remains blocked until a provider is configured."}</span><p className="story-note">Hifield has automated screenplay development, cast/world design, scene breakdown and shot queuing. This is not yet a finished movie: background worker execution, video-provider access, voice/audio generation and final rendering still need to be connected and verified.</p></div>}
  </section>;
}
