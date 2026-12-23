import React,{useState} from "react";

export default function FilmPipelineConsole({request,apiBase,onActingTrack}){
  const [planId,setPlanId]=useState("");
  const [filmTitle,setFilmTitle]=useState("Untitled Hifield Film");
  const [sceneId,setSceneId]=useState("scene-01");
  const [sceneText,setSceneText]=useState("");
  const [visualStyle,setVisualStyle]=useState("cinematic naturalism");
  const [runtime,setRuntime]=useState(120);
  const [readiness,setReadiness]=useState(null);
  const [releaseReadiness,setReleaseReadiness]=useState(null);
  const [character,setCharacter]=useState("Narrator");
  const [voice,setVoice]=useState("alloy");
  const [dialogue,setDialogue]=useState("");
  const [correctionText,setCorrectionText]=useState("");
  const [correctionEmotion,setCorrectionEmotion]=useState("neutral");
  const [correctionDelivery,setCorrectionDelivery]=useState("natural");
  const [correctionInstructions,setCorrectionInstructions]=useState("Keep the character identity and accent consistent. Preserve every supplied word.");
  const [replaceDialogueId,setReplaceDialogueId]=useState("");
  const [dialogueAssets,setDialogueAssets]=useState([]);
  const [dialogueCandidate,setDialogueCandidate]=useState(null);
  const [dialogueAnimation,setDialogueAnimation]=useState(null);
  const [dialogueActing,setDialogueActing]=useState(null);
  const [dialogueActingSummary,setDialogueActingSummary]=useState(null);
  const [reactiveChoreographyJson,setReactiveChoreographyJson]=useState("");
  const [reactiveEventsJson,setReactiveEventsJson]=useState("[]");
  const [reactiveCameraJson,setReactiveCameraJson]=useState("[]");
  const [reactiveReport,setReactiveReport]=useState(null);
  const [actingAssetId,setActingAssetId]=useState("");
  const [actingStyle,setActingStyle]=useState("");
  const [actingIntensity,setActingIntensity]=useState(0.7);
  const [actingEmotionBeatsJson,setActingEmotionBeatsJson]=useState("[]");
  const [facialRigProfileJson,setFacialRigProfileJson]=useState("{}");
  const [dialogueApprovalNote,setDialogueApprovalNote]=useState("");
  const [ackUnsyncedDialogue,setAckUnsyncedDialogue]=useState(false);
  const [start,setStart]=useState(0);
  const [duration,setDuration]=useState("");
  const [musicJson,setMusicJson]=useState("[]");
  const [audioPrompt,setAudioPrompt]=useState("");
  const [audioKind,setAudioKind]=useState("music");
  const [audioDuration,setAudioDuration]=useState(30);
  const [generatedAudio,setGeneratedAudio]=useState([]);
  const [audioStart,setAudioStart]=useState(0);
  const [audioDirection,setAudioDirection]=useState(null);
  const [audioVisualSync,setAudioVisualSync]=useState(null);
  const [syncCorrectionPlan,setSyncCorrectionPlan]=useState(null);
  const [lipSyncShotId,setLipSyncShotId]=useState("");
  const [lipSyncAssetId,setLipSyncAssetId]=useState("");
  const [visualLipSync,setVisualLipSync]=useState(null);
  const [lipSyncOffset,setLipSyncOffset]=useState("0.15");
  const [lipSyncCorrection,setLipSyncCorrection]=useState(null);
  const [lipSyncApprovalNote,setLipSyncApprovalNote]=useState("Reviewed the retimed acting preview on the character rig.");
  const [syncApprovalNote,setSyncApprovalNote]=useState("Reviewed the film-wide audio-visual synchronization report.");
  const [ackSyncFlags,setAckSyncFlags]=useState(false);
  const [referencesJson,setReferencesJson]=useState("[]");
  const [continuityReview,setContinuityReview]=useState(null);
  const [qualityReview,setQualityReview]=useState(null);
  const [directorReview,setDirectorReview]=useState(null);
  const [directorApprovalNote,setDirectorApprovalNote]=useState("");
  const [directorCuts,setDirectorCuts]=useState([]);
  const [finalCutReport,setFinalCutReport]=useState(null);
  const [semanticReview,setSemanticReview]=useState(null);
  const [storyIntelligence,setStoryIntelligence]=useState(null);
  const [screenplayText,setScreenplayText]=useState("");
  const [scriptSceneRequirements,setScriptSceneRequirements]=useState("[]");
  const [scriptVerification,setScriptVerification]=useState(null);
  const [repairTasks,setRepairTasks]=useState([]);
  const [repairApprovalNote,setRepairApprovalNote]=useState("");
  const [ackRepairFlags,setAckRepairFlags]=useState(false);
  const [qualityApprovalNote,setQualityApprovalNote]=useState("");
  const [ackFlags,setAckFlags]=useState(false);
  const [result,setResult]=useState(null);
  const [renderStatus,setRenderStatus]=useState(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState("");
  const [notice,setNotice]=useState("");

  async function run(action,actionCue=null){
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
      }else if(action==="releaseReadiness"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/release-readiness");
        setReleaseReadiness(data);setNotice("Integrated production and release checklist refreshed.");
      }else if(action==="dialogue"){
        if(!dialogue.trim())throw new Error("Enter dialogue text first.");
        const line={text:dialogue,character,voice,start:Number(start)||0};
        if(duration!=="")line.duration=Number(duration);
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/dialogue",{method:"POST",body:JSON.stringify({lines:[line]})});
        setNotice("Dialogue voice generated and saved to this plan.");setDialogue("");
        const current=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/readiness");
        setReadiness(current);setResult(data);
      }else if(action==="loadDialogueAssets"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/audio-assets");
        const active=(data.assets||[]).filter(item=>item.kind==="dialogue");
        setDialogueAssets(active);setNotice("Loaded "+active.length+" active dialogue takes. Previous approved takes remain archived as backups.");
      }else if(action==="generateDialogueCorrection"){
        if(!correctionText.trim())throw new Error("Enter the corrected dialogue exactly as it should be spoken.");
        const body={text:correctionText,character,voice,instructions:correctionInstructions,emotion:correctionEmotion,delivery:correctionDelivery};
        if(replaceDialogueId)body.replaces_asset_id=replaceDialogueId;
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/dialogue-corrections",{method:"POST",body:JSON.stringify(body)});
        setDialogueCandidate(data.candidate);setActingAssetId(data.candidate.id);setDialogueAnimation(null);setDialogueApprovalNote("");setAckUnsyncedDialogue(false);
        setNotice("Corrected voice take generated. "+(data.lip_sync.status==="aligned"?"Audio word timing and facial keyframes created.":"Lip-sync alignment unavailable; manual sync review is required.")+" Original dialogue remains active until approval.");
      }else if(action==="generateDialogueActing"){
        const assetId=actingAssetId||dialogueCandidate?.id;
        if(!assetId)throw new Error("Load dialogue takes or generate a new take first.");
        const emotionBeats=JSON.parse(actingEmotionBeatsJson||"[]");
        if(!Array.isArray(emotionBeats)||emotionBeats.length>40)throw new Error("Emotion beats must be a JSON array with no more than 40 entries.");
        const characterProfile=JSON.parse(facialRigProfileJson||"{}");
        if(!characterProfile||typeof characterProfile!=="object"||Array.isArray(characterProfile))throw new Error("Character facial rig profile must be a JSON object.");
        const body={fps:24,acting_intensity:Number(actingIntensity),emotion_beats:emotionBeats,character_profile:characterProfile};
        if(dialogueCandidate?.id===assetId){body.emotion=dialogueCandidate.emotion||correctionEmotion;body.delivery=dialogueCandidate.delivery||correctionDelivery;}
        if(actingStyle)body.performance_style=actingStyle;
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/dialogue-corrections/"+encodeURIComponent(assetId)+"/acting",{method:"POST",body:JSON.stringify(body)});
        const fullTrack=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/dialogue-corrections/"+encodeURIComponent(assetId)+"/acting");
        setDialogueActingSummary({...data,asset_id:assetId});setDialogueActing(fullTrack);onActingTrack?.(fullTrack);
        setNotice("Unified audio-driven acting created and connected to the Live Digital Actor Stage: "+data.keyframe_count+" frames, "+data.facial_channels+" facial channels and "+data.body_gaze_channels+" body/gaze channels.");
      }else if(action==="loadDialogueActing"){
        const assetId=dialogueActingSummary?.asset_id||actingAssetId||dialogueCandidate?.id;
        if(!assetId)throw new Error("Select a dialogue take first.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/dialogue-corrections/"+encodeURIComponent(assetId)+"/acting");
        setDialogueActing(data);onActingTrack?.(data);setNotice("Unified acting timeline loaded and connected to the Live Digital Actor Stage. Review the face, gaze and body channels before Blender import.");
      }else if(action==="loadDialogueLipSync"){
        if(!dialogueCandidate)throw new Error("Generate a dialogue correction candidate first.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/dialogue-corrections/"+encodeURIComponent(dialogueCandidate.id)+"/lip-sync");
        setDialogueAnimation(data);setNotice("Audio-aligned facial performance loaded: "+data.aligned_words.length+" timed words and "+data.keyframe_count+" keyframes.");
      }else if(action==="approveDialogueCorrection"){
        if(!dialogueCandidate)throw new Error("Generate a dialogue correction candidate first.");
        if(dialogueApprovalNote.trim().length<8)throw new Error("Enter an approval note of at least 8 characters.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/dialogue-corrections/"+encodeURIComponent(dialogueCandidate.id)+"/approve",{method:"POST",body:JSON.stringify({note:dialogueApprovalNote,acknowledge_unsynced:ackUnsyncedDialogue})});
        setDialogueCandidate(data.asset);setDialogueApprovalNote("");setNotice("Corrected dialogue approved and set active. Original take retained as backup. Reassemble the film to use it.");
        const assets=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/audio-assets");
        setDialogueAssets((assets.assets||[]).filter(item=>item.kind==="dialogue"));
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
      }else if(action==="generateAudio"){
        if(!audioPrompt.trim()||audioPrompt.trim().length<8)throw new Error("Describe the music or sound effect in at least 8 characters.");
        const endpoint=audioKind==="music"?"generate-music":"generate-sfx";
        const body={prompt:audioPrompt,duration_seconds:Number(audioDuration)||30,start:Number(audioStart)||0,volume:audioKind==="music"?35:80,fade_in:audioKind==="music"?2:0,fade_out:audioKind==="music"?3:0};
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/"+endpoint,{method:"POST",body:JSON.stringify(body)});
        setGeneratedAudio(items=>[data.asset,...items]);setAudioPrompt("");
        setNotice((audioKind==="music"?"Original music":"Sound effect")+" generated and saved to this plan.");
        const current=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/readiness");
        setReadiness(current);
      }else if(action==="audioDirection"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/audio-direction",{method:"POST"});
        setAudioDirection(data);setNotice("AI soundtrack cue sheet created. Review cues and generate the ones you want.");
      }else if(action==="useAudioCue"){
        const cue=actionCue;
        setAudioPrompt(cue.prompt);setAudioKind(cue.kind==="music"?"music":"sfx");
        setAudioDuration(cue.kind==="music"?Math.max(1,Math.round(cue.duration_seconds)):cue.duration_seconds);setAudioStart(cue.timeline_start_seconds||0);
        setNotice("Cue loaded into the audio generator. Review the prompt and generate when ready.");
      }else if(action==="reactiveChoreography"){
        const choreography=JSON.parse(reactiveChoreographyJson||"{}");
        const reactionEvents=JSON.parse(reactiveEventsJson||"[]");
        const cameraShots=JSON.parse(reactiveCameraJson||"[]");
        if(!choreography||typeof choreography!=="object"||Array.isArray(choreography))throw new Error("Choreography must be a JSON object.");
        if(!Array.isArray(reactionEvents)||!Array.isArray(cameraShots))throw new Error("Reaction events and camera shots must be JSON arrays.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/reactive-choreography",{method:"POST",body:JSON.stringify({choreography,reaction_events:reactionEvents,camera_shots:cameraShots})});
        setReactiveReport(data);setNotice("Multi-character reactive acting cues generated and saved. Review the timing and camera coverage before applying them to rigs.");
      }else if(action==="loadReactiveChoreography"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/reactive-choreography");
        setReactiveReport(data);setNotice("Saved reactive acting report loaded.");
      }else if(action==="quality"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/quality-review",{method:"POST"});
        setQualityReview(data);setNotice("Visual quality preflight completed. Review all findings before approval.");
      }else if(action==="director"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/director-review",{method:"POST"});
        setDirectorReview(data);setNotice("Film-level director pass completed. Review and approve the revision plan before export.");
      }else if(action==="approveDirector"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/director-review/approve",{method:"POST",body:JSON.stringify({note:directorApprovalNote})});
        setDirectorReview({...directorReview,status:data.status});setDirectorApprovalNote("");setNotice("Director review approved. Export is unlocked if the other release gates are current.");
      }else if(action==="semanticReview"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/semantic-review",{method:"POST"});
        setSemanticReview(data);setNotice("Multi-frame cinematic analysis completed. Review the evidence and best-shot shortlist before editing.");
      }else if(action==="loadSemanticReview"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/semantic-review");
        setSemanticReview(data);setNotice("Saved cinematic intelligence report loaded.");
      }else if(action==="storyIntelligence"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/story-intelligence",{method:"POST"});
        setStoryIntelligence(data);setNotice("Film-level story-flow audit completed. Review the beat map and editorial questions.");
      }else if(action==="loadStoryIntelligence"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/story-intelligence");
        setStoryIntelligence(data);setNotice("Saved story intelligence report loaded.");
      }else if(action==="scriptVerification"){
        const sceneRequirements=JSON.parse(scriptSceneRequirements||"[]");
        if(!Array.isArray(sceneRequirements))throw new Error("Scene requirements must be a JSON array.");
        if(!screenplayText.trim()&&!sceneRequirements.length)throw new Error("Paste the screenplay or provide scene requirements.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/script-verification",{method:"POST",body:JSON.stringify({screenplay_text:screenplayText,scene_requirements:sceneRequirements,include_audio_transcription:true})});
        setScriptVerification(data);setNotice("Script-to-film verification completed. Review visual evidence, dialogue checks and replacement briefs.");
      }else if(action==="loadScriptVerification"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/script-verification");
        setScriptVerification(data);setNotice("Saved script-to-film verification loaded.");
      }else if(action==="createScriptRepairs"){
        if(!scriptVerification)throw new Error("Run or load script-to-film verification first.");
        if(scriptVerification.status==="stale")throw new Error("The screenplay verification is stale. Rerun it against the current footage.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/script-repair-tasks",{method:"POST"});
        const existingIds=new Set(repairTasks.map(item=>item.task_id));
        setRepairTasks(items=>[...items,...(data.tasks||[]).filter(item=>!existingIds.has(item.task_id))]);
        setNotice(data.tasks_created+" screenplay-directed repair tasks prepared. No generation credits were used. "+(data.excluded_dialogue_findings?.length||0)+" dialogue-only findings remain assigned to audio correction.");
      }else if(action==="finalCut"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/final-cut-review",{method:"POST"});
        setFinalCutReport(data);setNotice("Dialogue-aware final-cut recommendations are ready. Review them before changing the timeline.");
      }else if(action==="createCuts"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/director-cuts",{method:"POST",body:JSON.stringify({title:filmTitle})});
        setDirectorCuts(data.versions||[]);setNotice("Three editable director-cut versions created. Render any version to preview it.");
      }else if(action==="loadCuts"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/director-cuts");
        setDirectorCuts(data.versions||[]);setNotice("Saved director-cut versions loaded.");
      }else if(action==="renderCut"){
        const version=actionCue;
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/director-cuts/"+encodeURIComponent(version.version_id)+"/render",{method:"POST"});
        setDirectorCuts(items=>items.map(item=>item.version_id===version.version_id?{...item,render:data.render,render_status_endpoint:data.render_status_endpoint}:item));
        setNotice(version.name+" preview render queued.");
      }else if(action==="checkCutRender"){
        const version=actionCue;
        if(!version.render?.job_id)throw new Error("Render this cut first.");
        const data=await request("/pipeline/renders/"+encodeURIComponent(version.render.job_id));
        setDirectorCuts(items=>items.map(item=>item.version_id===version.version_id?{...item,render:data}:item));
        setNotice(data.status==="succeeded"?"Director-cut preview is ready.":("Render status: "+data.status));
      }else if(action==="prepareRepairs"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/repair-tasks",{method:"POST"});
        setRepairTasks(data.tasks||[]);setNotice(data.tasks_created+" repair briefs prepared. No generation credits were used.");
      }else if(action==="loadRepairs"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/repair-tasks");
        setRepairTasks(data.tasks||[]);setNotice("Saved repair briefs loaded.");
      }else if(action==="submitRepair"){
        const task=actionCue;
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/repair-tasks/"+encodeURIComponent(task.task_id)+"/submit",{method:"POST"});
        setRepairTasks(items=>items.map(item=>item.task_id===task.task_id?{...item,status:data.status,queue_job_id:data.job_id,generation_submitted:true}:item));
        setNotice("Repair queued. The Hifield worker will submit it to Kling Omni; provider charges may apply.");
      }else if(action==="evaluateRepair"){
        const task=actionCue;
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/repair-tasks/"+encodeURIComponent(task.task_id)+"/evaluate",{method:"POST"});
        setRepairTasks(items=>items.map(item=>item.task_id===task.task_id?{...item,status:data.status,evaluation:data.evaluation}:item));
        setAckRepairFlags(false);setNotice("Replacement evaluation completed. Review identity and neighboring-shot findings before approval.");
      }else if(action==="approveRepair"){
        const task=actionCue;
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/repair-tasks/"+encodeURIComponent(task.task_id)+"/approve",{method:"POST",body:JSON.stringify({note:repairApprovalNote,acknowledge_flags:ackRepairFlags})});
        setRepairTasks(items=>items.map(item=>item.task_id===task.task_id?{...item,status:data.status,replacement_approved:true}:item));
        setRepairApprovalNote("");setAckRepairFlags(false);setNotice("Replacement approved and installed as the shot source. Run fresh continuity and visual quality reviews before assembly.");
      }else if(action==="approveQuality"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/quality-review/approve",{method:"POST",body:JSON.stringify({note:qualityApprovalNote})});
        setQualityReview({...qualityReview,status:data.status});setNotice("Visual quality review approved. Film assembly can proceed if continuity is also approved.");
      }else if(action==="continuity"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/continuity-review",{method:"POST"});
        setContinuityReview(data);setAckFlags(false);setNotice("Continuity scan completed. Human approval is required before assembly.");
      }else if(action==="approve"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/continuity-review/approve",{method:"POST",body:JSON.stringify({acknowledge_flags:ackFlags,note:"Reviewed continuity report and accepted the production release decision."})});
        setContinuityReview({...continuityReview,status:data.status});setNotice("Continuity review approved. Film assembly is now unlocked.");
      }else if(action==="audioVisualSync"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/audio-visual-sync",{method:"POST",body:JSON.stringify({tolerance_seconds:0.12})});
        setAudioVisualSync(data);setAckSyncFlags(false);setNotice("Film-wide audio-visual synchronization report generated. Review dialogue, acting, music and picture coverage before approval.");
      }else if(action==="loadAudioVisualSync"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/audio-visual-sync");
        setAudioVisualSync(data);setAckSyncFlags(false);setNotice(data.stale?"Saved synchronization report is stale; rerun the review.":"Saved synchronization report loaded.");
      }else if(action==="syncCorrectionPlan"){
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/audio-visual-sync/correction-plan",{method:"POST"});
        setSyncCorrectionPlan(data);setNotice("Correction plan prepared. No audio, acting or picture was changed.");
      }else if(action==="visualLipSync"){
        if(!lipSyncShotId.trim()||!lipSyncAssetId)throw new Error("Select a completed shot and active dialogue asset.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/shots/"+encodeURIComponent(lipSyncShotId)+"/visual-lip-sync",{method:"POST",body:JSON.stringify({dialogue_asset_id:lipSyncAssetId,sample_fps:2,tolerance_seconds:0.22})});
        setVisualLipSync(data);setLipSyncCorrection(null);setNotice("Visual lip-sync analysis completed. Review the frame evidence and confidence limitations.");
      }else if(action==="createLipSyncCorrection"){
        if(!visualLipSync?.report_id||!lipSyncAssetId)throw new Error("Run visual lip-sync verification first.");
        const offset=lipSyncOffset.trim()===""?null:Number(lipSyncOffset);
        if(offset!==null&&(!Number.isFinite(offset)||Math.abs(offset)>1.5))throw new Error("Director-confirmed offset must be between -1.5 and +1.5 seconds.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/shots/"+encodeURIComponent(visualLipSync.shot_id)+"/visual-lip-sync/correction",{method:"POST",body:JSON.stringify({dialogue_asset_id:lipSyncAssetId,manual_offset_seconds:offset})});
        setLipSyncCorrection(data);if(data.preview_acting_track)onActingTrack?.(data.preview_acting_track);setLipSyncApprovalNote("Reviewed the retimed acting preview on the character rig.");
        setNotice(data.preview_acting_track?"Retimed acting candidate connected to the Stage for preview. Original saved acting and footage remain unchanged.":"Correction recommendations prepared. Enter a confirmed offset and create a preview before approval.");
      }else if(action==="approveLipSyncCorrection"){
        if(!lipSyncCorrection?.correction_id)throw new Error("Create a retiming preview first.");
        if(lipSyncApprovalNote.trim().length<8)throw new Error("Enter an approval note of at least 8 characters.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/visual-lip-sync/corrections/"+encodeURIComponent(lipSyncCorrection.correction_id)+"/approve",{method:"POST",body:JSON.stringify({note:lipSyncApprovalNote})});
        setDialogueActing(data.acting_track);onActingTrack?.(data.acting_track);setLipSyncCorrection({...lipSyncCorrection,approval_status:"approved"});
        setNotice("Corrected acting track saved as a new version and sent to the Live Digital Actor Stage. Original track and footage are retained; rerun lip-sync and film-wide sync reviews.");
      }else if(action==="approveAudioVisualSync"){
        if(syncApprovalNote.trim().length<8)throw new Error("Enter an approval note of at least 8 characters.");
        const data=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/audio-visual-sync/approve",{method:"POST",body:JSON.stringify({note:syncApprovalNote,acknowledge_flags:ackSyncFlags})});
        setAudioVisualSync({...audioVisualSync,review_status:data.status,approval_note:syncApprovalNote});const current=await request("/pipeline/plans/"+encodeURIComponent(planId)+"/readiness");setReadiness(current);setNotice("Audio-visual synchronization approved. Assembly is unlocked if all other release gates remain current.");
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
    }catch(e){setError(e instanceof SyntaxError?"Check the JSON fields and try again.":e.message||"Pipeline action failed.");}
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
      <div className="pcc-pipeline-actions"><button className="outline-button" disabled={busy} onClick={()=>run("readiness")}>Check readiness</button><button className="primary-button" disabled={busy||!planId.trim()||(readiness&&readiness.next_action!=="assemble")} onClick={()=>run("assemble")}>Assemble & render <span>↗</span></button></div>
      {readiness&&<div className="pcc-status"><span>Shots completed <b>{readiness.completed_shots}/{readiness.expected_shots}</b></span><span>Missing shots <b>{readiness.missing_shots?.length||0}</b></span><span>Dialogue assets <b>{readiness.dialogue_assets??0}</b></span><span>Identity refs <b>{readiness.identity_references??0}</b></span><span>Continuity <b>{readiness.continuity_review||"not_run"}</b></span><span>Audio/visual sync <b>{readiness.audio_visual_sync_review||"not_run"}</b></span><span>Next action <b>{readiness.next_action}</b></span></div>}
      {readiness?.missing_shots?.length>0&&<p className="story-note">Waiting for: {readiness.missing_shots.join(", ")}</p>}
      <button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("releaseReadiness")}>Run integrated release checklist</button>
      {releaseReadiness&&<div className="pcc-status">
        <div className="eyebrow">UNIFIED PRODUCTION RELEASE GATE · {releaseReadiness.status?.replaceAll("_"," ")}</div>
        <span>Completed shots <b>{releaseReadiness.production?.completed_shots}/{releaseReadiness.production?.expected_shots}</b></span>
        <span>Blockers <b>{releaseReadiness.blocker_count}</b></span><span>Warnings <b>{releaseReadiness.warning_count}</b></span>
        {releaseReadiness.stages?.map(stage=><span key={stage.id}>{stage.id.replaceAll("_"," ")} <b>{stage.status.replaceAll("_"," ")}</b></span>)}
        {releaseReadiness.blockers?.map(item=><p className="story-note" key={item.code}>BLOCKER · {item.detail}</p>)}
        {releaseReadiness.warnings?.map(item=><p className="story-note" key={item.code}>ADVISORY · {item.detail}</p>)}
        <p className="story-note">Next action: {releaseReadiness.workflow?.next_action?.replaceAll("_"," ")}. Human approvals remain mandatory; rendering is a separate operation.</p>
      </div>}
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
      <div className="eyebrow">DIALOGUE & PERFORMANCE CORRECTION</div><h3>Correct a line and regenerate the performance</h3>
      <p className="story-note">Create a new voice take with a directed emotional tone and delivery style. Hifield attempts word-timestamp alignment and creates facial animation keyframes. The current approved take stays active until you approve the replacement.</p>
      <div className="pcc-pipeline-actions"><button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("loadDialogueAssets")}>Load active dialogue takes</button></div>
      <label className="pcc-pipeline-label">REPLACE EXISTING TAKE (OPTIONAL)
        <select value={replaceDialogueId} onChange={e=>setReplaceDialogueId(e.target.value)}>
          <option value="">Create a new dialogue take</option>
          {dialogueAssets.map(asset=><option key={asset.id} value={asset.id}>{asset.character||"Narrator"} · {asset.text?.slice(0,90)||asset.label} · {asset.id}</option>)}
        </select>
      </label>
      <label className="pcc-pipeline-label">CORRECTED DIALOGUE<textarea rows="4" value={correctionText} onChange={e=>setCorrectionText(e.target.value)} placeholder="Enter the exact corrected words. Hifield instructs the voice provider not to paraphrase."/></label>
      <div className="pcc-pipeline-grid">
        <label className="pcc-pipeline-label">EMOTIONAL INTENTION
          <select value={correctionEmotion} onChange={e=>setCorrectionEmotion(e.target.value)}>
            {["neutral","happy","sad","angry","fearful","surprised"].map(value=><option key={value} value={value}>{value}</option>)}
          </select>
        </label>
        <label className="pcc-pipeline-label">VOCAL DELIVERY
          <select value={correctionDelivery} onChange={e=>setCorrectionDelivery(e.target.value)}>
            {["whisper","natural","restrained","projected","shout","singing","urgent"].map(value=><option key={value} value={value}>{value}</option>)}
          </select>
        </label>
      </div>
      <label className="pcc-pipeline-label">PERFORMANCE DIRECTION<textarea rows="2" value={correctionInstructions} onChange={e=>setCorrectionInstructions(e.target.value)}/></label>
      <button className="primary-button" disabled={busy||!planId.trim()||!correctionText.trim()} onClick={()=>run("generateDialogueCorrection")}>Generate corrected voice & lip-sync</button>
      {dialogueCandidate&&<div className="pcc-status">
        <span>Candidate <b>{dialogueCandidate.id}</b></span>
        <span>Status <b>{dialogueCandidate.status}</b></span>
        <span>Lip-sync <b>{dialogueCandidate.lip_sync?.status}</b></span>
        <span>Timed words <b>{dialogueCandidate.lip_sync?.aligned_word_count||0}</b></span>
        <span>Facial keyframes <b>{dialogueCandidate.lip_sync?.keyframe_count||0}</b></span>
        <span>Delivery <b>{dialogueCandidate.delivery} · {dialogueCandidate.emotion}</b></span>
        <audio controls preload="metadata" style={{width:"100%"}} src={apiBase+dialogueCandidate.url}/>
        {dialogueCandidate.lip_sync?.status==="aligned"&&<button className="outline-button" disabled={busy} onClick={()=>run("loadDialogueLipSync")}>Load facial animation timeline</button>}
        <label className="pcc-pipeline-label">DIALOGUE TAKE FOR ACTING
          <select value={actingAssetId||dialogueCandidate?.id||""} onChange={e=>{setActingAssetId(e.target.value);setDialogueActingSummary(null);setDialogueActing(null);}}>
            <option value="">Select a dialogue take</option>
            {dialogueAssets.map(asset=><option key={asset.id} value={asset.id}>{asset.character||"Narrator"} · {asset.text?.slice(0,70)||asset.label} · {asset.id}</option>)}
            {dialogueCandidate&&<option value={dialogueCandidate.id}>{dialogueCandidate.character||"Narrator"} · New candidate · {dialogueCandidate.id}</option>}
          </select>
        </label>
        <div className="pcc-pipeline-grid">
          <label className="pcc-pipeline-label">ACTING STYLE
            <select value={actingStyle} onChange={e=>setActingStyle(e.target.value)}>
              <option value="">Automatic from delivery</option>
              {["conversational","confident","restrained","emphatic","storytelling"].map(value=><option key={value} value={value}>{value}</option>)}
            </select>
          </label>
          <label className="pcc-pipeline-label">ACTING INTENSITY (0.25–1.5)
            <input type="number" min="0.25" max="1.5" step="0.05" value={actingIntensity} onChange={e=>setActingIntensity(e.target.value)}/>
          </label>
        </div>
        <label className="pcc-pipeline-label">DIRECTOR-AUTHORED EMOTION / GAZE BEATS · JSON
          <textarea rows="4" value={actingEmotionBeatsJson} onChange={e=>setActingEmotionBeatsJson(e.target.value)} placeholder={'[{"start_seconds":0.5,"end_seconds":2.2,"emotion":"fearful","intensity":0.85,"gaze_x":-0.4,"gaze_y":0.1,"direction":"Notices danger off screen"}]'}/>
        </label>
        <p className="story-note">Use up to 40 timed beats. Optional fields: asymmetry (-1 to 1), eye_contact (true/false), micro_expression and micro_expression_seconds, plus gesture (open, restrained, defensive, point, reach, withdraw, grounded), reaction (partner_speaks, interruption, reveal, threat, silence, touch), posture (upright, forward, withdrawn, relaxed), and gaze_x/gaze_y. These are authored cues, not AI emotion detection.</p>
        <label className="pcc-pipeline-label">CHARACTER-SPECIFIC FACIAL RIG PROFILE · JSON
          <textarea rows="3" value={facialRigProfileJson} onChange={e=>setFacialRigProfileJson(e.target.value)} placeholder={'{"profile_id":"MayaRig-v1","expression_gain":0.9,"asymmetry_gain":0.35,"micro_expression_gain":0.45,"disabled_channels":["nose_wrinkle"]}'}/>
        </label>
        <p className="story-note">Optional rig profile: expression_gain, asymmetry_gain, micro_expression_gain, body_emotion_gain and body_gesture_gain are each 0–1; disabled_channels lists unsupported facial controls. Body controls and eye controls must exist on the character rig.</p>
        <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!(actingAssetId||dialogueCandidate?.id)} onClick={()=>run("generateDialogueActing")}>Generate full audio-driven acting</button>{dialogueActingSummary&&<button className="outline-button" disabled={busy} onClick={()=>run("loadDialogueActing")}>Load full acting timeline</button>}</div>
        {dialogueActingSummary&&<p className="story-note">Acting track {dialogueActingSummary.acting_id} · {dialogueActingSummary.keyframe_count} frames · {dialogueActingSummary.aligned_word_count} timed words · {dialogueActingSummary.phoneme_count||0} phones ({dialogueActingSummary.phoneme_method||"pending"}) · {dialogueActingSummary.facial_channels} facial channels · {dialogueActingSummary.body_gaze_channels} body/gaze channels · {dialogueActingSummary.performance_style} delivery direction · {dialogueActingSummary.emotion_beats||0} authored emotion beats · {dialogueActingSummary.facial_acting_intelligence?.micro_expression_frames||0} micro-expression frames · {dialogueActingSummary.full_body_acting?.reactive_frames||0} reactive body frames.</p>}
        {dialogueActing&&<div className="pcc-status"><span>Unified acting <b>{dialogueActing.acting_id}</b></span><span>Facial reconstruction <b>{dialogueActing.facial_reconstruction_summary?.channels_generated||0} channels</b></span><span>Coarticulation <b>{dialogueActing.facial_reconstruction_summary?.coarticulation_transition_seconds||"—"}s</b></span><span>Duration <b>{dialogueActing.duration_seconds}s</b></span><span>Peak vocal energy <b>{dialogueActing.vocal_features?.peak_energy}</b></span><span>Mean pitch <b>{dialogueActing.vocal_features?.median_pitch_hz||"Unvoiced"} Hz</b></span><span>Phoneme articulation <b>{dialogueActing.phoneme_timeline?.phoneme_count||0} phones · {dialogueActing.phoneme_timeline?.method||"not supplied"}</b></span><span>Body/gaze channels <b>{dialogueActing.channel_groups?.body_and_gaze?.join(", ")}</b></span><span>Facial channels <b>{dialogueActing.channel_groups?.facial?.join(", ")}</b></span><p className="story-note">Blender importer: engine/tools/hifield_blender_audio_acting.py · JSON endpoint: /api/v1/platform/pipeline/plans/{planId}/dialogue-corrections/{dialogueCandidate.id}/acting</p><p className="story-note">One shared transcription drives audio word timing, vocal energy, pitch, head movement, gaze and gesture intensity. Phoneme sequence is estimated inside word timestamps; this is not acoustic forced alignment. Face and eye controls depend on a compatible Hifield character rig.</p></div>}
        {dialogueAnimation&&<><p className="story-note">Audio timing: {dialogueAnimation.timing_method} · {dialogueAnimation.aligned_words.length} words · {dialogueAnimation.keyframe_count} frames at {dialogueAnimation.fps} fps.</p><p className="story-note">Timed words: {dialogueAnimation.aligned_words.slice(0,40).map(item=>item.word+" ("+item.start.toFixed(2)+"–"+item.end.toFixed(2)+"s)").join(" · ")}</p><p className="story-note">Animation endpoint: /api/v1/platform/pipeline/plans/{planId}/dialogue-corrections/{dialogueCandidate.id}/lip-sync</p></>}
        {dialogueCandidate.status==="pending_approval"&&<>
          <label className="pcc-pipeline-label">APPROVAL NOTE<textarea rows="2" value={dialogueApprovalNote} onChange={e=>setDialogueApprovalNote(e.target.value)} placeholder="Confirm that the corrected wording and voice performance are acceptable."/></label>
          {dialogueCandidate.lip_sync?.status!=="aligned"&&<label className="pcc-pipeline-label"><input type="checkbox" checked={ackUnsyncedDialogue} onChange={e=>setAckUnsyncedDialogue(e.target.checked)}/> I reviewed the audio and acknowledge that automatic lip-sync alignment is unavailable.</label>}
          <button className="primary-button" disabled={busy||dialogueApprovalNote.trim().length<8||(dialogueCandidate.lip_sync?.status!=="aligned"&&!ackUnsyncedDialogue)} onClick={()=>run("approveDialogueCorrection")}>Approve corrected take & replace active dialogue</button>
        </>}
        {dialogueCandidate.status==="approved"&&<p className="story-note">Approved and active. The original dialogue take is retained as a backup. Reassemble the film to use the corrected take.</p>}
      </div>}
      <p className="story-note">Alignment uses audio-derived word boundaries with estimated visemes inside each word; it is not phoneme-level forced alignment. A compatible transcription endpoint and API key are required. Approval never deletes the original voice take.</p>
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">AI VISUAL QUALITY SUPERVISOR</div><h3>Inspect picture quality before export</h3>
      <p className="story-note">Analyzes up to 240 frames per shot for black frames, blur, noise, exposure flicker, abrupt image changes, resolution and shot-to-shot color differences. Also reports edge-distribution composition proxies and coarse global movement indicators. Critical defects block approval.</p>
      <button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("quality")}>Run visual quality review</button>
      {qualityReview&&<><div className="pcc-status"><span>Status <b>{qualityReview.status}</b></span><span>Shots checked <b>{qualityReview.shots_reviewed}</b></span><span>Frames analyzed <b>{qualityReview.frames_analyzed}</b></span><span>Average score <b>{qualityReview.average_quality_score}/100</b></span><span>Critical <b>{qualityReview.critical_findings}</b></span><span>Warnings <b>{qualityReview.warnings}</b></span><span>Semantic reviews <b>{qualityReview.semantic_reviews_completed||0}</b></span><span>Semantic warnings <b>{qualityReview.semantic_warnings||0}</b></span></div>
      {qualityReview.shots?.map(shot=><div className="pcc-status" key={shot.shot_id}><span><b>{shot.shot_id}</b> · {shot.status} · {shot.metadata?.width}×{shot.metadata?.height} · Score {shot.quality_score}/100 · {shot.samples_analyzed} frames</span><p className="story-note">Luma variation: {shot.temporal_metrics?.luminance_stddev} · Flicker indicator: {shot.temporal_metrics?.flicker_score} · Frame-change spikes: {shot.temporal_metrics?.frame_difference_spikes} · Global movement: {shot.temporal_metrics?.estimated_global_translation_mean}px · Motion jitter: {shot.temporal_metrics?.global_motion_jitter} · Optical-flow pairs: {shot.temporal_metrics?.optical_flow_pairs} · Flow global: {shot.temporal_metrics?.optical_flow_global_motion_mean ?? "not installed"} · Flow local: {shot.temporal_metrics?.optical_flow_local_motion_mean ?? "not installed"} · Flow jitter: {shot.temporal_metrics?.optical_flow_jitter ?? "not installed"} · Edge centroid: {shot.samples?.[Math.floor((shot.samples?.length||1)/2)]?.edge_centroid?.join(", ")}</p>{shot.semantic_review&&<><p className="story-note"><b>SEMANTIC REVIEW · {shot.semantic_review.status}</b> · Confidence {shot.semantic_review.confidence??"—"} · {shot.semantic_review.summary||shot.semantic_review.reason||"No semantic summary."}</p>{shot.semantic_review.composition_notes?.map((note,i)=><p className="story-note" key={shot.shot_id+"-composition-"+i}>Composition: {note}</p>)}{shot.semantic_review.findings?.map((finding,i)=><p className="story-note" key={shot.shot_id+"-semantic-"+i}><b>AI {finding.severity.toUpperCase()} · {finding.category}</b>: {finding.description} {finding.recommendation} (confidence {finding.confidence})</p>)}</>}{shot.findings?.map((finding,i)=><p className="story-note" key={shot.shot_id+"-"+i}><b>{finding.severity.toUpperCase()} · {finding.code}</b>: {finding.message} {finding.recommendation}</p>)}</div>)}
      {qualityReview.limitations?.map((item,i)=><p className="story-note" key={"quality-limit-"+i}>{item}</p>)}
      {qualityReview.status==="awaiting_human_approval"&&<><label className="pcc-pipeline-label">HUMAN REVIEW NOTE<input value={qualityApprovalNote} onChange={e=>setQualityApprovalNote(e.target.value)} placeholder="Describe your review of the picture and warnings (minimum 8 characters)"/></label><button className="primary-button" disabled={busy||qualityApprovalNote.trim().length<8} onClick={()=>run("approveQuality")}>Approve visual quality review</button></>}</>}
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">FILM-LEVEL DIRECTOR & EDITORIAL SUPERVISION</div><h3>Review the complete cut</h3>
      <p className="story-note">Analyze shot order, pacing, repeated framing, scene-boundary transitions, dialogue coverage and existing picture/continuity findings. Hifield creates a prioritized revision plan; it never changes approved footage automatically.</p>
      <button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("director")}>Run director review</button>
      {directorReview&&<>
        <div className="pcc-status"><span>Status <b>{directorReview.status}</b></span><span>Runtime <b>{directorReview.film_runtime_seconds}s</b></span><span>Shots <b>{directorReview.shots_reviewed}</b></span><span>Critical <b>{directorReview.critical_findings}</b></span><span>Warnings <b>{directorReview.warnings}</b></span><span>Editorial notes <b>{directorReview.notes}</b></span></div>
        <p className="story-note">{directorReview.director_summary}</p>
        {directorReview.revision_plan?.map((item,i)=><div className="pcc-status" key={"director-"+i}><span><b>{item.priority} · {item.category}</b> · {item.shot_ids?.join(", ")||"Film-wide"}</span><p className="story-note">{item.action}</p></div>)}
        {directorReview.limitations?.map((item,i)=><p className="story-note" key={"director-limit-"+i}>{item}</p>)}
        {directorReview.status==="awaiting_human_approval"&&<><label className="pcc-pipeline-label">DIRECTOR REVIEW NOTE<input value={directorApprovalNote} onChange={e=>setDirectorApprovalNote(e.target.value)} placeholder="Confirm you reviewed the cut and revision priorities (minimum 8 characters)"/></label><button className="primary-button" disabled={busy||directorApprovalNote.trim().length<8} onClick={()=>run("approveDirector")}>Approve director review for export</button></>}
      </>}
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">DIRECTOR'S CUT WORKBENCH</div><h3>Compare alternative edits</h3>
      <p className="story-note">Create three separate editable EDL versions from the approved source: the unchanged master, a tighter pacing cut based on flagged overlong shots, and a cinematic transition cut with restrained dissolves at scene changes. Your approved master and source shots remain untouched.</p>
      <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!directorReview||directorReview.status!=="approved"} onClick={()=>run("createCuts")}>Create alternative cuts</button><button className="outline-button" disabled={busy} onClick={()=>run("loadCuts")}>Load saved cuts</button></div>
      {directorCuts.map(version=><div className="pcc-status" key={version.version_id}>
        <span><b>{version.name}</b> · {version.duration_seconds}s {version.stale?<b> · STALE SOURCE</b>:null}</span>
        <p className="story-note">{version.description}</p>
        <p className="story-note">Changes: {version.changes?.length||0} · {version.changes?.map(change=>change.shot_id+(change.to_seconds?" ("+change.from_seconds+"s → "+change.to_seconds+"s)": " ("+change.transition+")")).join(", ")||"No changes"}</p>
        <div className="pcc-pipeline-actions"><button className="outline-button" disabled={busy||version.stale} onClick={()=>run("renderCut",version)}>Render preview</button>{version.render?.job_id&&<button className="outline-button" disabled={busy} onClick={()=>run("checkCutRender",version)}>Refresh preview status</button>}</div>
        {version.render&&<p className="story-note">Preview status: {version.render.status} · {version.render.message||""}</p>}
        {version.render?.output_url&&<video controls preload="metadata" style={{width:"100%",maxHeight:360,borderRadius:12,background:"#08090c"}} src={apiBase+version.render.output_url}/>}
      </div>)}
    </div>
    <div className="panel pcc-panel">
      <div className="panel pcc-panel">
      <div className="eyebrow">SEMANTIC FILM UNDERSTANDING</div><h3>Visual story intelligence</h3>
      <p className="story-note">Analyze five chronological frames per shot to inspect action progression, subject/object persistence, composition and story alignment. Hifield ranks candidate shots using transparent advisory scores; no footage or timeline is changed.</p>
      <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!planId.trim()} onClick={()=>run("semanticReview")}>Run cinematic analysis</button><button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("loadSemanticReview")}>Load latest analysis</button></div>
      {semanticReview&&<>
        <p className="story-note">Status: {semanticReview.status} · {semanticReview.shots_analyzed}/{semanticReview.shots_requested} shots analyzed · {semanticReview.frames_per_shot||5} frames/shot · {semanticReview.scenes_analyzed} scenes · {semanticReview.film_concerns?.length||0} concerns</p>
        {semanticReview.best_shot_rankings?.length>0&&<div className="pcc-status"><b>BEST-SHOT SHORTLIST</b><p className="story-note">Advisory ranking only. Compare the score components and watch the original footage before choosing a take.</p>{semanticReview.best_shot_rankings.map(item=><p className="story-note" key={"rank-"+item.shot_id}>#{item.rank} · <b>{item.shot_id}</b> · {item.cinematic_score}/100 · {item.selection} — alignment {item.score_components.metadata_alignment}, readability {item.score_components.readability}, composition {item.score_components.composition_clarity}, temporal coherence {item.score_components.temporal_coherence}</p>)}</div>}
        {semanticReview.shot_analyses?.map((item,i)=><div className="pcc-status" key={item.shot_id||i}>
          <b>{item.shot_id||"Shot"} · {item.scene_id||"Scene"} · {item.status}</b>
          {item.frame_urls?.length>0&&<div style={{display:"grid",gridTemplateColumns:"repeat(auto-fit,minmax(110px,1fr))",gap:8,marginTop:8}}>{item.frame_urls.map((url,j)=><img key={url} alt={"Frame "+(j+1)+" of "+item.shot_id} loading="lazy" style={{width:"100%",maxHeight:150,objectFit:"contain",borderRadius:8,background:"#08090c"}} src={apiBase+url}/>)}</div>}
          {item.error?<p className="story-note">{item.error}</p>:<>
            <p className="story-note">Visible action: {item.visible_action}</p><p className="story-note">Movement progression: {item.movement_progression}</p><p className="story-note">Subjects: {(item.visible_subjects||[]).join(", ")||"Not confidently identified"}</p>
            <p className="story-note">Subject/object persistence: {item.character_object_persistence}</p><p className="story-note">Tone: {item.visual_tone} · Story function: {item.possible_story_function}</p>
            <p className="story-note">Alignment: {item.metadata_alignment}/100 · Readability: {item.readability}/100 · Composition: {item.composition_clarity}/100 · Temporal coherence: {item.temporal_coherence}/100</p>
            <p className="story-note">Composition: {item.composition}</p>
            {(item.continuity_observations||[]).map((x,j)=><p className="story-note" key={"continuity-"+j}>Sequence observation: {x}</p>)}
            {(item.concerns||[]).map((x,j)=><p className="story-note" key={j}>Concern: {x}</p>)}
            <p className="story-note">Uncertainty: {item.uncertainty}</p>
          </>}
        </div>)}
        {semanticReview.limitations?.map((x,i)=><p className="story-note" key={"semantic-limit-"+i}>{x}</p>)}
      </>}
    <div className="panel pcc-panel">
      <div className="eyebrow">FILM-LEVEL STORY INTELLIGENCE</div><h3>Story flow & narrative beat map</h3>
      <p className="story-note">Combine the director's shot sequence with cinematic visual evidence to map scene progression, likely beat functions, dialogue coverage and potential story-flow gaps. Findings are editorial questions, not automatic script diagnoses.</p>
      <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!planId.trim()} onClick={()=>run("storyIntelligence")}>Analyze story flow</button><button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("loadStoryIntelligence")}>Load story report</button></div>
      {storyIntelligence&&<>
        <p className="story-note">Status: {storyIntelligence.status} · {storyIntelligence.shots_reviewed} shots · {storyIntelligence.scenes_reviewed} scenes · {storyIntelligence.film_runtime_seconds}s · {storyIntelligence.beat_transitions} beat transitions</p>
        <p className="story-note">{storyIntelligence.summary}</p>
        <div className="pcc-status"><b>NARRATIVE BEAT COUNTS</b>{Object.entries(storyIntelligence.beat_counts||{}).map(([name,count])=><p className="story-note" key={name}>{name.replaceAll("_"," ")}: {count}</p>)}</div>
        <div className="pcc-status"><b>SCENE FLOW</b>{storyIntelligence.scene_flow?.map(scene=><div key={scene.scene_id}><p className="story-note"><b>{scene.order+1}. {scene.scene_id}</b> · {scene.duration_seconds}s · {scene.shot_ids.length} shots · {scene.distinct_beat_count} beat types</p><p className="story-note">Beats: {scene.beat_sequence.join(" → ")}</p><p className="story-note">Visual tone: {scene.visual_tone_sequence.join(" → ")||"No visual tone evidence"}</p><p className="story-note">{scene.editorial_question}</p></div>)}</div>
        <div className="pcc-status"><b>STORY-FLOW REVIEW QUESTIONS</b>{storyIntelligence.findings?.length?storyIntelligence.findings.map((item,i)=><div key={item.code+"-"+i}><p className="story-note"><b>{item.severity.toUpperCase()} · {item.title}</b></p><p className="story-note">{item.detail}</p><p className="story-note">Recommendation: {item.recommendation}</p><p className="story-note">Affected scenes: {(item.scene_ids||[]).join(", ")||"Film-wide"} · shots: {(item.shot_ids||[]).join(", ")||"—"}</p></div>):<p className="story-note">No heuristic story-flow concerns were raised. Human review is still recommended.</p>}</div>
        {storyIntelligence.limitations?.map((item,i)=><p className="story-note" key={"story-limit-"+i}>{item}</p>)}
      </>}
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">INTELLIGENT SCRIPT-TO-FILM VERIFICATION</div><h3>Screenplay fidelity & performance audit</h3>
      <p className="story-note">Compare your original screenplay and scene requirements with sampled generated footage. Provide scene requirements as a JSON array; each item may include scene_id, description, required_actions, required_characters, character_intentions, expected_dialogue, and shot_requirements (shot_id-specific overrides). Dialogue is checked against speech transcribed from each shot when audio is available.</p>
      <label className="pcc-pipeline-label">ORIGINAL SCREENPLAY<textarea rows="7" value={screenplayText} onChange={e=>setScreenplayText(e.target.value)} placeholder="Paste the original screenplay or the relevant film draft here…"/></label>
      <label className="pcc-pipeline-label">SCENE REQUIREMENTS JSON<textarea rows="8" value={scriptSceneRequirements} onChange={e=>setScriptSceneRequirements(e.target.value)} placeholder={'[{"scene_id":"scene-1","description":"…","required_actions":["…"],"required_characters":["…"],"character_intentions":{"Maya":"…"},"expected_dialogue":[{"character":"Maya","text":"…"}],"shot_requirements":[{"shot_id":"scene-1-SH01","required_actions":["…"]}]}]'}/></label>
      <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!planId.trim()} onClick={()=>run("scriptVerification")}>Verify screenplay against footage</button><button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("loadScriptVerification")}>Load verification</button></div>
      {scriptVerification&&<>
        <p className="story-note">Status: {scriptVerification.status} · {scriptVerification.shots_reviewed} shots · {scriptVerification.findings_count} review findings · {scriptVerification.targeted_replacement_shots?.length||0} replacement briefs</p>
        <p className="story-note">{scriptVerification.summary}</p>
        <div className="pcc-status"><b>VERIFICATION FINDINGS</b>{scriptVerification.findings?.length?scriptVerification.findings.map((item,i)=><div key={item.code+"-"+item.shot_id+"-"+i}><p className="story-note"><b>{item.severity.toUpperCase()} · {item.code.replaceAll("_"," ")}</b> · {item.shot_id} · {item.character||""}</p><p className="story-note">{item.detail}</p><p className="story-note">Recommendation: {item.recommendation}</p></div>):<p className="story-note">No gaps were raised by the sampled verification. This is not proof of complete script fidelity.</p>}</div>
        <div className="pcc-status"><b>SHOT-BY-SHOT VERIFICATION</b>{scriptVerification.shot_verifications?.map(item=><div key={item.shot_id}><p className="story-note"><b>{item.shot_id}</b> · {item.scene_id}</p><p className="story-note">Action: {item.visual_verification?.action_status||"unknown"} · Intention: {item.visual_verification?.intention_alignment||"unknown"} · Story deviation: {item.visual_verification?.story_deviation||"unknown"} · Confidence: {item.visual_verification?.confidence??0}%</p><p className="story-note">Visual evidence: {item.visual_verification?.action_evidence||item.visual_verification?.error||"Unavailable"}</p><p className="story-note">Dialogue: {item.dialogue_verification?.status||"not checked"} · {item.dialogue_verification?.transcript||item.dialogue_verification?.note||"No dialogue transcript"}</p>{item.dialogue_verification?.comparisons?.map((line,j)=><p className="story-note" key={"dialogue-compare-"+j}>Expected ({line.character||"speaker"}): {line.expected} · Heard: {line.transcribed||"unverified"} · Match: {line.status} · Similarity: {line.similarity??"—"}</p>)}<p className="story-note">Character checks: {(item.visual_verification?.character_checks||[]).map(x=>x.name+": "+x.status).join(", ")||"No character checks returned"}</p><p className="story-note">Intention evidence: {item.visual_verification?.intention_evidence||"—"}</p><p className="story-note">Uncertainty: {item.visual_verification?.uncertainty||"—"}</p></div>)}</div>
        <div className="pcc-status"><b>TARGETED REPLACEMENT SHOT BRIEFS</b>{scriptVerification.targeted_replacement_shots?.length?scriptVerification.targeted_replacement_shots.map((item,i)=><div key={item.shot_id+"-"+i}><p className="story-note"><b>{item.priority.toUpperCase()} · {item.shot_id}</b> · {item.scene_id}</p><p className="story-note">Reason: {item.reason}</p><p className="story-note">Replacement direction: {item.replacement_direction}</p><p className="story-note">Human approval required; source footage is unchanged.</p></div>):<p className="story-note">No replacement brief was generated.</p>}</div>
        {scriptVerification.limitations?.map((item,i)=><p className="story-note" key={"script-limit-"+i}>{item}</p>)}
      </>}
    </div>
      <div className="eyebrow">AI DIRECTOR · FINAL CUT</div><h3>Dialogue-aware editorial decisions</h3>
      <p className="story-note">Analyze scene beats, shot pacing and saved dialogue timing. Hifield proposes holds, trims or extensions but never changes the approved edit automatically.</p>
      <button className="primary-button" disabled={busy||!planId.trim()} onClick={()=>run("finalCut")}>Analyze final cut</button>
      {finalCutReport&&<>
        <p className="story-note">{finalCutReport.shots_reviewed} shots · {finalCutReport.scenes_reviewed} scenes · {finalCutReport.dialogue_assets_checked} dialogue assets checked</p>
        {finalCutReport.shot_decisions?.map((item,i)=><div className="pcc-status" key={item.shot_id||i}>
          <span><b>{item.shot_id}</b> · {item.scene_id} · {item.beat} · <b>{item.editorial_decision.replaceAll("_"," ")}</b></span>
          <p className="story-note">{item.reason}</p>
          <p className="story-note">Suggested trim: in {item.suggested_trim.in_seconds}s / out {item.suggested_trim.out_seconds}s · Dialogue overlaps: {item.dialogue_overlaps.length}</p>
        </div>)}
        {finalCutReport.limitations?.map((item,i)=><p className="story-note" key={"final-cut-limit-"+i}>{item}</p>)}
      </>}
    </div>
    <div className="eyebrow">AUTONOMOUS SHOT REPAIR & REPLACEMENT</div><h3>Generate, evaluate and approve a repair</h3>
      <p className="story-note">Prepare shot-specific briefs from QA findings, then explicitly submit selected repairs to Kling Omni. Generation may incur provider charges. Hifield merges the returned segment into the original shot while retaining its original audio and duration. A replacement cannot enter the film until it is evaluated and you approve it.</p>
      <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!planId.trim()||!scriptVerification||scriptVerification.status==="stale"} onClick={()=>run("createScriptRepairs")}>Create repairs from screenplay findings</button><button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("prepareRepairs")}>Prepare tasks from latest QA</button><button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("loadRepairs")}>Load saved tasks</button></div><p className="story-note">Screenplay-directed tasks require a current visual quality review and saved canonical identity references. Creating briefs is free; submitting an individual task to Kling Omni is a separate paid action. Dialogue-only mismatches are not sent to video repair because the current repair workflow preserves source audio.</p>
      {repairTasks.map(task=><div className="pcc-status" key={task.task_id}>
        <span><b>{task.shot_id}</b> · {task.finding?.source==="script_fidelity"?"SCREENPLAY FIDELITY":task.finding?.severity?.toUpperCase()} · {task.finding?.code||task.finding?.category} · target {task.target_timestamp_seconds}s · <b>{task.status}</b></span>
        <p className="story-note">{task.finding?.description||task.finding?.message}</p>{task.finding?.replacement_direction&&<p className="story-note">Screenplay correction: {task.finding.replacement_direction}</p>}
        <p className="story-note">References: {task.canonical_references?.map(ref=>ref.name).join(", ")||"No canonical references saved"} · Previous: {task.neighbor_context?.previous?.shot_id||"none"} · Next: {task.neighbor_context?.next?.shot_id||"none"}</p>
        <textarea rows="4" readOnly value={task.repair_prompt}/>
        {task.replacement_video_url&&<div className="pcc-pipeline-grid">
          <label className="pcc-pipeline-label">ORIGINAL SHOT<video controls preload="metadata" style={{width:"100%",borderRadius:12,background:"#08090c"}} src={apiBase+task.source_video_url}/></label>
          <label className="pcc-pipeline-label">REPAIRED SHOT<video controls preload="metadata" style={{width:"100%",borderRadius:12,background:"#08090c"}} src={apiBase+task.replacement_video_url}/></label>
        </div>}
        {task.status==="prepared_for_human_review"||task.status==="failed"?<button className="primary-button" disabled={busy} onClick={()=>run("submitRepair",task)}>Submit repair to Kling Omni</button>:null}
        {task.status==="queued"?<p className="story-note">Queued job: {task.queue_job_id||"worker processing"} · Start the autonomous Hifield worker.</p>:null}
        {task.status==="replacement_ready_for_review"?<button className="outline-button" disabled={busy} onClick={()=>run("evaluateRepair",task)}>Evaluate replacement</button>:null}
        {task.evaluation&&<><p className="story-note">Evaluation: {task.evaluation.status} · sampled frames {task.evaluation.frames_sampled} · flagged identity checks {task.evaluation.flagged_identity_checks} · flagged boundaries {task.evaluation.flagged_neighbor_boundaries}</p>
          {task.evaluation.identity_checks?.map((check,index)=><p className="story-note" key={"identity-"+index}>{check.entity_name} at {check.timestamp_seconds}s: {check.verdict||check.perceptual_verdict||"uncertain"} · similarity {check.similarity_score??"n/a"} · {check.semantic?.summary||check.semantic?.reason||check.semantic_error||""}</p>)}
          {task.evaluation.neighbor_boundary_checks?.map((check,index)=><p className="story-note" key={"boundary-"+index}>{check.boundary} boundary: {check.verdict||"uncertain"} · similarity {check.similarity_score??"n/a"} · {check.error||""}</p>)}
        </>}
        {task.status==="awaiting_human_approval"?<>
          <label className="pcc-pipeline-label">APPROVAL NOTE<textarea rows="2" value={repairApprovalNote} onChange={e=>setRepairApprovalNote(e.target.value)} placeholder="Explain why you accept this replacement…"/></label>
          {(task.evaluation?.flagged_identity_checks||task.evaluation?.flagged_neighbor_boundaries||task.evaluation?.status!=="screened")&&<label className="pcc-pipeline-label"><input type="checkbox" checked={ackRepairFlags} onChange={e=>setAckRepairFlags(e.target.checked)}/> I reviewed and acknowledge the flagged or uncertain evaluation findings.</label>}
          <button className="primary-button" disabled={busy||repairApprovalNote.trim().length<8||((task.evaluation?.flagged_identity_checks||task.evaluation?.flagged_neighbor_boundaries||task.evaluation?.status!=="screened")&&!ackRepairFlags)} onClick={()=>run("approveRepair",task)}>Approve replacement & update shot</button>
        </>:null}
        {task.status==="approved_replacement"&&<p className="story-note">Replacement installed. Fresh continuity and visual quality reviews are required before film assembly.</p>}
        {task.last_error&&<p className="story-note">Last worker error: {task.last_error}</p>}
      </div>)}
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">CONTINUITY RELEASE GATE</div><h3>Verify character identity before export</h3>
      <label className="pcc-pipeline-label">CANONICAL REFERENCES JSON<textarea rows="5" value={referencesJson} onChange={e=>setReferencesJson(e.target.value)} placeholder="Add JSON references using local /media/ image URLs"/></label>
      <p className="story-note">Save at least one canonical character or prop reference. Each JSON entry needs name, entity_type, reference_image_url, description and visual_attributes. Use a local /media/ image URL. Updating references resets previous approval.</p>
      <div className="pcc-pipeline-actions"><button className="outline-button" disabled={busy} onClick={()=>run("saveReferences")}>Save references</button><button className="outline-button" disabled={busy} onClick={()=>run("continuity")}>Run continuity scan</button></div>
      {continuityReview&&<div className="pcc-status"><span>Review status <b>{continuityReview.status}</b></span><span>Shots checked <b>{continuityReview.shots_reviewed}</b></span><span>Flags <b>{continuityReview.flagged_comparisons}</b></span></div>}
      {continuityReview?.status==="awaiting_human_approval"&&<><label className="pcc-pipeline-label"><input type="checkbox" checked={ackFlags} onChange={e=>setAckFlags(e.target.checked)}/> I reviewed and acknowledge the flagged comparisons.</label><button className="primary-button" disabled={busy||(continuityReview.flagged_comparisons>0&&!ackFlags)} onClick={()=>run("approve")}>Approve continuity for assembly</button></>}
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">INTELLIGENT AUDIO DIRECTOR</div><h3>Direct the soundtrack</h3>
      <p className="story-note">Analyze the ordered shot plan and create a scene-aware music, Foley, ambience and transition cue sheet. This step plans audio; it does not spend generation credits.</p>
      <button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("audioDirection")}>Generate soundtrack direction</button>
      {audioDirection&&<><div className="pcc-status"><span>Directed cues <b>{audioDirection.cue_count}</b></span><span>Audio assets generated <b>No</b></span></div>
      {audioDirection.overall_mix_notes?.map((note,i)=><p className="story-note" key={"mix-"+i}>{note}</p>)}
      <div className="audio-cue-list">{audioDirection.cues?.map(cue=><div className="pcc-status" key={cue.cue_id}><span><b>{cue.kind.toUpperCase()}</b> · {cue.scene_id} / {cue.shot_id||"scene"} · {cue.timeline_start_seconds}s</span><span>{cue.duration_seconds}s · {cue.volume_percent}%</span><p>{cue.prompt}</p><button className="outline-button" disabled={busy} onClick={()=>run("useAudioCue",cue)}>Use this cue</button></div>)}</div></>}
      <div className="eyebrow">GENERATIVE MUSIC & SOUND DESIGN</div><h3>Create original audio</h3>
      <div className="pcc-pipeline-grid">
        <label className="pcc-pipeline-label">AUDIO TYPE<select value={audioKind} onChange={e=>{setAudioKind(e.target.value);setAudioDuration(e.target.value==="music"?30:5);}}><option value="music">Original instrumental music</option><option value="sfx">Sound effect / Foley</option></select></label>
        <label className="pcc-pipeline-label">DURATION (SECONDS)<input type="number" min={audioKind==="music"?1:0.5} max={audioKind==="music"?180:30} step={audioKind==="music"?1:0.5} value={audioDuration} onChange={e=>setAudioDuration(e.target.value)}/></label>
      </div>
      <label className="pcc-pipeline-label">TIMELINE START (SECONDS)<input type="number" min="0" step="0.1" value={audioStart} onChange={e=>setAudioStart(e.target.value)}/></label>
      <label className="pcc-pipeline-label">AUDIO DIRECTION<textarea rows="3" value={audioPrompt} onChange={e=>setAudioPrompt(e.target.value)} placeholder={audioKind==="music"?"A tense orchestral underscore, low strings, restrained percussion, gradual crescendo…":"A heavy metal door slowly creaking open in a large empty hall…"} /></label>
      <button className="primary-button" disabled={busy||!planId.trim()||audioPrompt.trim().length<8} onClick={()=>run("generateAudio")}>Generate & save {audioKind==="music"?"music":"sound effect"}</button>
      <p className="story-note">Music uses Stability Stable Audio 3.0 (instrumental). Sound effects and Foley use ElevenLabs Sound Effects v3. Add the matching provider API keys. Generated assets are saved at the selected timeline position and included in the final audio mix.</p>
      {generatedAudio.map(asset=><div className="pcc-status" key={asset.id}><span>{asset.label}</span><span>{asset.duration_seconds?asset.duration_seconds.toFixed(1)+" sec":"duration unprobed"}</span><audio controls preload="none" src={apiBase+asset.url}/></div>)}
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">MUSIC & SOUND</div><h3>Attach music assets</h3>
      <label className="pcc-pipeline-label">MUSIC ASSETS JSON<textarea rows="4" value={musicJson} onChange={e=>setMusicJson(e.target.value)} /></label>
      <p className="story-note">Optional: attach additional existing local /media/ music assets. Original music and sound effects can now be generated in the panel above.</p><button className="outline-button" disabled={busy} onClick={()=>run("saveMusic")}>Save music assets to plan</button>
    </div>
    <div className="panel pcc-panel">
      <div className="eyebrow">FILM-WIDE AUDIO-VISUAL SYNCHRONIZATION</div><h3>Synchronize picture, dialogue and performance</h3>
      <p className="story-note">Build a film timeline and audit dialogue coverage, acting-track duration, missing character performances, same-character overlaps and soundtrack tails. The report is advisory; it never edits your footage or EDL.</p>
      <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!planId.trim()} onClick={()=>run("audioVisualSync")}>Run synchronization review</button><button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("loadAudioVisualSync")}>Load saved review</button></div>
      <div className="pcc-pipeline-actions"><button className="outline-button" disabled={busy||!planId.trim()||!audioVisualSync||audioVisualSync.stale} onClick={()=>run("syncCorrectionPlan")}>Generate correction plan</button></div>
      <div className="eyebrow">VISUAL LIP-SYNC VERIFICATION</div>
      <p className="story-note">Sample the completed shot and compare visible mouth movement with audio-timed dialogue words. This is a sparse visual check, not phoneme-level proof.</p>
      <div className="pcc-pipeline-grid">
        <label className="pcc-pipeline-label">SHOT ID<input value={lipSyncShotId} onChange={e=>setLipSyncShotId(e.target.value)} placeholder="e.g. shot-01"/></label>
        <label className="pcc-pipeline-label">ACTIVE DIALOGUE ASSET<select value={lipSyncAssetId} onChange={e=>setLipSyncAssetId(e.target.value)}><option value="">Select dialogue asset</option>{dialogueAssets.map(asset=><option key={asset.id} value={asset.id}>{asset.character||"Dialogue"} · {asset.id}</option>)}</select></label>
      </div>
      <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!planId.trim()||!lipSyncShotId.trim()||!lipSyncAssetId} onClick={()=>run("visualLipSync")}>Verify visual lip-sync</button><button className="outline-button" disabled={busy||!planId.trim()} onClick={()=>run("loadDialogueAssets")}>Load active dialogue assets</button></div>
      {visualLipSync&&<div className="pcc-status"><span>Shot <b>{visualLipSync.shot_id}</b></span><span>Status <b>{visualLipSync.status}</b></span><span>Score <b>{visualLipSync.score===null?"Not enough evidence":visualLipSync.score+"/100"}</b></span><span>Visible face frames <b>{visualLipSync.face_visible_samples}/{visualLipSync.sample_count}</b></span><span>Speech samples <b>{visualLipSync.speech_samples??0}</b></span><span>Mouth transitions <b>{visualLipSync.mouth_transitions??0}</b></span>{visualLipSync.findings?.map((finding,i)=><p key={"lip-finding-"+i}>{finding}</p>)}{visualLipSync.frame_urls?.length>0&&<div className="pcc-pipeline-actions">{visualLipSync.frame_urls.slice(0,8).map((url,i)=><img key={"lip-frame-"+i} src={apiBase+url} alt={"Lip-sync sample frame "+(i+1)} loading="lazy" style={{width:"112px",maxHeight:"112px",objectFit:"contain",borderRadius:"8px"}}/>)}</div>}{visualLipSync.limitations?.map((item,i)=><p className="story-note" key={"lip-limit-"+i}>{item}</p>)}</div>}
      {visualLipSync&&<div className="pcc-status">
        <div className="eyebrow">AUTOMATIC LIP-SYNC CORRECTION & RETIMING</div>
        <p className="story-note">Create a separate retimed acting candidate. Sparse vision samples do not calculate a reliable phoneme offset, so confirm the offset after reviewing the frames.</p>
        <label className="pcc-pipeline-label">DIRECTOR-CONFIRMED ACTING OFFSET (SECONDS; -1.5 TO +1.5)<input type="number" min="-1.5" max="1.5" step="0.01" value={lipSyncOffset} onChange={e=>setLipSyncOffset(e.target.value)} placeholder="e.g. 0.15"/></label>
        <div className="pcc-pipeline-actions"><button className="primary-button" disabled={busy||!visualLipSync.report_id} onClick={()=>run("createLipSyncCorrection")}>Build correction preview</button></div>
        {lipSyncCorrection&&<><span>Candidate <b>{lipSyncCorrection.status}</b></span><span>Proposed actions <b>{lipSyncCorrection.action_count}</b></span>
          {lipSyncCorrection.actions?.map((action,i)=><p key={"lip-correction-"+i}><b>{action.priority?.toUpperCase()} · {action.action?.replaceAll("_"," ")}</b><br/>{action.reason}<br/>{action.recommendation}</p>)}
          {lipSyncCorrection.preview_acting_track&&<><span>Preview frames <b>{lipSyncCorrection.preview_acting_track.keyframe_count}</b></span><span>Retiming <b>{lipSyncCorrection.preview_acting_track.retiming?.offset_seconds}s</b></span><span>Timed words <b>{lipSyncCorrection.preview_acting_track.aligned_words?.length||0}</b></span><label className="pcc-pipeline-label">APPROVAL NOTE<input value={lipSyncApprovalNote} onChange={e=>setLipSyncApprovalNote(e.target.value)}/></label><button className="primary-button" disabled={busy||lipSyncCorrection.approval_status==="approved"||lipSyncApprovalNote.trim().length<8} onClick={()=>run("approveLipSyncCorrection")}>Approve new acting-track version</button></>}
          {lipSyncCorrection.safety?.map((item,i)=><p className="story-note" key={"lip-safety-"+i}>{item}</p>)}
        </>}
      </div>}
      {audioVisualSync&&<><div className="pcc-status"><span>Review <b>{audioVisualSync.review_status||audioVisualSync.status}</b></span><span>Runtime <b>{audioVisualSync.duration_seconds}s</b></span><span>Dialogue <b>{audioVisualSync.summary?.dialogue_assets||0}</b></span><span>Acting tracks <b>{audioVisualSync.summary?.acting_tracks||0}</b></span></div>
        <div className="pcc-status"><span>Shots <b>{audioVisualSync.summary?.completed_shots||0}/{audioVisualSync.summary?.shots||0}</b></span><span>Warnings <b>{audioVisualSync.summary?.issue_counts?.warning||0}</b></span><span>Info <b>{audioVisualSync.summary?.issue_counts?.info||0}</b></span></div>
        {audioVisualSync.issues?.map((issue,i)=><div className="pcc-status" key={issue.code+"-"+i}><span><b>{issue.severity?.toUpperCase()}</b> · {issue.title}</span><span>{issue.asset_id||issue.shot_id||""}</span><p>{issue.detail}</p><p>{issue.recommendation}</p></div>)}
        {audioVisualSync.stale&&<p className="engine-error">This report is stale because picture, audio or acting assets changed. Run a fresh review.</p>}
        {audioVisualSync.review_status==="awaiting_human_approval"&&!audioVisualSync.stale&&<><label className="pcc-pipeline-label">APPROVAL NOTE<input value={syncApprovalNote} onChange={e=>setSyncApprovalNote(e.target.value)}/></label><label className="pcc-pipeline-label"><input type="checkbox" checked={ackSyncFlags} onChange={e=>setAckSyncFlags(e.target.checked)}/> I reviewed and acknowledge the synchronization warnings.</label><button className="primary-button" disabled={busy||syncApprovalNote.trim().length<8||((audioVisualSync.summary?.issue_counts?.warning||0)>0&&!ackSyncFlags)} onClick={()=>run("approveAudioVisualSync")}>Approve synchronization for assembly</button></>}
        <details><summary>Shot and audio timeline</summary>{audioVisualSync.shot_timeline?.map(shot=><p className="story-note" key={shot.shot_id}>{shot.shot_id} · {shot.start_seconds}s–{shot.end_seconds}s · {shot.status}</p>)}{audioVisualSync.audio_timeline?.map(asset=><p className="story-note" key={asset.asset_id}>{asset.label} · {asset.start_seconds}s–{asset.end_seconds}s · picture coverage {Math.round(asset.picture_coverage*100)}%</p>)}</details>
        {audioVisualSync.limitations?.map((item,i)=><p className="story-note" key={"sync-limit-"+i}>{item}</p>)}
      </>}
    </div>
    {(result||renderStatus)&&<div className="panel pcc-panel"><div className="eyebrow">ASSEMBLY RESULT</div><h3>{renderStatus?.status||result?.execution_state||"Ready"}</h3>{result?.render?.job_id&&<><p className="story-note">Render job: {result.render.job_id}</p><button className="outline-button" disabled={busy} onClick={()=>run("poll")}>Refresh render status</button></>}{renderStatus?.output_url&&<p><a href={apiBase+renderStatus.output_url} target="_blank" rel="noreferrer">Open rendered film</a></p>}</div>}
    {error&&<div className="engine-error">{error}</div>}{notice&&<div className="pcc-result">{notice}</div>}
  </div>;
}
