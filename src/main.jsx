import React, { useEffect, useMemo, useState } from "react";
import { createRoot } from "react-dom/client";
import Stage3D from "./Stage3D.jsx";
import ProductionControlCenter from "./ProductionControlCenter.jsx";
import CharacterReconstructionStudio from "./CharacterReconstructionStudio.jsx";
import ProjectAssetLibrary from "./ProjectAssetLibrary.jsx";
import HifieldCloud from "./HifieldCloud.jsx";
import AuthGate from "./AuthGate.jsx";
import { supabase } from "./supabaseClient.js";
import {
  Activity, ArrowUpRight, Bell, BookOpen, Box, Check, ChevronDown, Clapperboard, ImagePlus, Music, ScanSearch,
  Clock3, Command, Film, FolderOpen, Gauge, Headphones, HelpCircle, Layers3, Video,
  Menu, MoreHorizontal, Plus, Search, Settings2, Sparkles, Users, WandSparkles,
  X, Zap, Cloud
} from "lucide-react";
import "./styles.css";

const initialProjects = [
  { id: 1, title: "The Last Signal", genre: "SCI-FI THRILLER", updated: "Edited 18 min ago", progress: 68, status: "In production", tone: "violet", initials: "LS" },
  { id: 2, title: "A Kingdom of Dust", genre: "FANTASY EPIC", updated: "Edited yesterday", progress: 24, status: "Story development", tone: "amber", initials: "KD" },
  { id: 3, title: "Blue Hour", genre: "DRAMA", updated: "Edited 3 days ago", progress: 100, status: "Ready to review", tone: "blue", initials: "BH" }
];

const projectCacheKey = (projectId, key) => `hifield:${projectId || "unassigned"}:${key}`;
const readProjectCache = (projectId, key, fallback) => {
  try { const raw = localStorage.getItem(projectCacheKey(projectId, key)); return raw === null ? fallback : JSON.parse(raw); }
  catch { return fallback; }
};
const writeProjectCache = (projectId, key, value) => {
  if (!projectId) return;
  try { localStorage.setItem(projectCacheKey(projectId, key), JSON.stringify(value)); } catch {}
};

const navGroups = [
  { label: "WORKSPACE", items: [
    { name: "Overview", icon: Gauge },
    { name: "My projects", icon: FolderOpen },
    { name: "Story architect", icon: BookOpen },
    { name: "Characters", icon: Users },
    { name: "World builder", icon: Layers3 },
    { name: "Continuity", icon: Activity },
    { name: "Visual consistency", icon: ScanSearch }
  ]},
  { label: "PRODUCTION", items: [
    { name: "Scene planner", icon: Layers3 },
    { name: "3D Stage", icon: Box },
    { name: "3D Character Lab", icon: Users },
    { name: "Shot & storyboard", icon: Clapperboard },
    { name: "Media lab", icon: ImagePlus },
    { name: "Video lab", icon: Video },
    { name: "Voice studio", icon: Headphones },
    { name: "Soundstage", icon: Music },
    { name: "Clip editor", icon: Clapperboard },
    { name: "Film editor", icon: Film },
    { name: "Assets library", icon: FolderOpen }
  ]},
  { label: "STUDIO OPERATIONS", items: [{ name: "Production Control Center", icon: Gauge }, { name: "Hifield Cloud", icon: Cloud }] }
];

function App() {
  const [active, setActive] = useState(() => new URLSearchParams(window.location.search).get("view") === "cloud" ? "Hifield Cloud" : "Overview");
  const [projects, setProjects] = useState(() => { try { return JSON.parse(localStorage.getItem("hifield-projects")) || initialProjects; } catch { return initialProjects; } });
  const [activeProjectId, setActiveProjectId] = useState(() => localStorage.getItem("hifield-active-project") || "");
  const [workspaceReady, setWorkspaceReady] = useState(false);
  const [workspaceProjectId, setWorkspaceProjectId] = useState("");
  const [workspaceSync, setWorkspaceSync] = useState("local");
  useEffect(() => { localStorage.setItem("hifield-projects", JSON.stringify(projects)); }, [projects]);
  const [showCreate, setShowCreate] = useState(false);
  const [showMobileNav, setShowMobileNav] = useState(false);
  const [query, setQuery] = useState("");
  const [projectTitle, setProjectTitle] = useState("");
  const [genre, setGenre] = useState("Science fiction");
  const [logline, setLogline] = useState("");
  const [toast, setToast] = useState("");
  const [storyPremise, setStoryPremise] = useState("");
  const [storyGenre, setStoryGenre] = useState("Science fiction");
  const [storyTone, setStoryTone] = useState("Atmospheric");
  const [storyFormat, setStoryFormat] = useState("Feature film");
  const [storyBrief, setStoryBrief] = useState(null);
  const [engineResult, setEngineResult] = useState(() => { try { return readProjectCache(localStorage.getItem("hifield-active-project"), "engine-story", null); } catch { return null; } });
  const [engineLoading, setEngineLoading] = useState(false);
  const [engineError, setEngineError] = useState("");
  const [engineHealth, setEngineHealth] = useState("unknown");
  const [screenplayMode, setScreenplayMode] = useState(false);
  const [leadName, setLeadName] = useState("");
  const [leadGoal, setLeadGoal] = useState("");
  const [mainObstacle, setMainObstacle] = useState("");
  const [stakes, setStakes] = useState("");
  const [outline, setOutline] = useState(() => { try { return readProjectCache(localStorage.getItem("hifield-active-project"), "screenplay", null); } catch { return null; } });
  useEffect(() => { if (outline) writeProjectCache(activeProjectId, "screenplay", outline); }, [outline, activeProjectId]);
  const [characters, setCharacters] = useState(() => { try { return readProjectCache(localStorage.getItem("hifield-active-project"), "characters", []); } catch { return []; } });
  const [characterName, setCharacterName] = useState("");
  const [characterRole, setCharacterRole] = useState("Protagonist");
  const [characterGoal, setCharacterGoal] = useState("");
  const [characterFlaw, setCharacterFlaw] = useState("");
  const [characterBackstory, setCharacterBackstory] = useState("");
  const [characterStyle, setCharacterStyle] = useState("Grounded cinematic realism");
  const [characterResult, setCharacterResult] = useState(null);
  const [characterLoading, setCharacterLoading] = useState(false);
  const [characterError, setCharacterError] = useState("");
  useEffect(() => { writeProjectCache(activeProjectId, "characters", characters); }, [characters, activeProjectId]);
  const [worlds, setWorlds] = useState(() => { try { return readProjectCache(localStorage.getItem("hifield-active-project"), "worlds", []); } catch { return []; } });
  const [worldName, setWorldName] = useState("");
  const [worldSetting, setWorldSetting] = useState("");
  const [worldEra, setWorldEra] = useState("Near future");
  const [worldRules, setWorldRules] = useState("");
  const [worldCulture, setWorldCulture] = useState("");
  const [worldMood, setWorldMood] = useState("Atmospheric and cinematic");
  const [worldResult, setWorldResult] = useState(null);
  const [worldLoading, setWorldLoading] = useState(false);
  const [worldError, setWorldError] = useState("");
  useEffect(() => { writeProjectCache(activeProjectId, "worlds", worlds); }, [worlds, activeProjectId]);
  const [scenes, setScenes] = useState(() => { try { return readProjectCache(localStorage.getItem("hifield-active-project"), "scenes", []); } catch { return []; } });
  const [continuityFacts, setContinuityFacts] = useState([]);
  const [continuityName, setContinuityName] = useState("");
  const [continuityType, setContinuityType] = useState("character");
  const [continuityDescription, setContinuityDescription] = useState("");
  const [continuityAttributes, setContinuityAttributes] = useState("");
  const [continuityFilter, setContinuityFilter] = useState("all");
  const [continuityLoading, setContinuityLoading] = useState(false);
  const [continuityError, setContinuityError] = useState("");
  const [visualReferenceUrl, setVisualReferenceUrl] = useState("");
  const [visualCandidateUrl, setVisualCandidateUrl] = useState("");
  const [visualEntityName, setVisualEntityName] = useState("");
  const [visualResult, setVisualResult] = useState(null);
  const [visualLoading, setVisualLoading] = useState(false);
  const [visualError, setVisualError] = useState("");
  const [visualProfiles, setVisualProfiles] = useState([]);
  const [visualProfileName, setVisualProfileName] = useState("");
  const [visualProfileType, setVisualProfileType] = useState("character");
  const [visualProfileDescription, setVisualProfileDescription] = useState("");
  const [visualProfileReference, setVisualProfileReference] = useState("");
  const [visualProfileAttributes, setVisualProfileAttributes] = useState("");
  const [visualProfileLoading, setVisualProfileLoading] = useState(false);
  const [visualProfileError, setVisualProfileError] = useState("");
  const [visualChecks, setVisualChecks] = useState([]);
  const [selectedVisualProfileId, setSelectedVisualProfileId] = useState("");
  const [continuityVideoUrl, setContinuityVideoUrl] = useState("");
  const [continuitySampleInterval, setContinuitySampleInterval] = useState(2);
  const [continuityThreshold, setContinuityThreshold] = useState(65);
  const [continuityScanLoading, setContinuityScanLoading] = useState(false);
  const [continuityScanError, setContinuityScanError] = useState("");
  const [continuityScanResult, setContinuityScanResult] = useState(null);
  const [continuityScanHistory, setContinuityScanHistory] = useState([]);
  const [temporalAnalysis, setTemporalAnalysis] = useState(null);
  const [temporalLoading, setTemporalLoading] = useState(false);
  const [temporalError, setTemporalError] = useState("");
  const [motionTracking, setMotionTracking] = useState(null);
  const [motionTrackingLoading, setMotionTrackingLoading] = useState(false);
  const [motionTrackingError, setMotionTrackingError] = useState("");
  const [motionTrackingFps, setMotionTrackingFps] = useState(2);
  const [reidentification, setReidentification] = useState(null);
  const [reidentificationLoading, setReidentificationLoading] = useState(false);
  const [reidentificationError, setReidentificationError] = useState("");
  const [performanceReport, setPerformanceReport] = useState(null);
  const [performanceLoading, setPerformanceLoading] = useState(false);
  const [performanceError, setPerformanceError] = useState("");
  const [performanceFps, setPerformanceFps] = useState(2);
  const [characterCreatorName, setCharacterCreatorName] = useState("");
  const [characterCreatorDescription, setCharacterCreatorDescription] = useState("");
  const [characterCreatorStyle, setCharacterCreatorStyle] = useState("cinematic realism");
  const [characterCreatorCostume, setCharacterCreatorCostume] = useState("");
  const [characterCreatorPalette, setCharacterCreatorPalette] = useState("");
  const [characterCreatorResult, setCharacterCreatorResult] = useState(null);
  const [characterCreatorLoading, setCharacterCreatorLoading] = useState(false);
  const [characterCreatorError, setCharacterCreatorError] = useState("");
  const [rig3DName, setRig3DName] = useState("Hifield Character");
  const [rig3DManifest, setRig3DManifest] = useState(null);
  const [rig3DLoading, setRig3DLoading] = useState(false);
  const [rig3DError, setRig3DError] = useState("");
  const [characterMesh, setCharacterMesh] = useState(null);
  const [characterMeshLoading, setCharacterMeshLoading] = useState(false);
  const [characterMeshError, setCharacterMeshError] = useState("");
  const [characterMeshStyle, setCharacterMeshStyle] = useState("cinematic_stylized");
  const [facialDialogue,setFacialDialogue]=useState("");
  const [facialDuration,setFacialDuration]=useState(4);
  const [facialEmotion,setFacialEmotion]=useState("neutral");
  const [facialDelivery,setFacialDelivery]=useState("natural");
  const [facialFps,setFacialFps]=useState(12);
  const [facialAnimation,setFacialAnimation]=useState(null);
  const [facialLoading,setFacialLoading]=useState(false);
  const [facialError,setFacialError]=useState("");
  const [facialVoiceAssetId,setFacialVoiceAssetId]=useState("");
  const [audioAlignedAnimation,setAudioAlignedAnimation]=useState(null);
  const [audioAlignLoading,setAudioAlignLoading]=useState(false);
  const [audioAlignError,setAudioAlignError]=useState("");
  const [performanceDirection,setPerformanceDirection]=useState(null);
  const [performanceDirectionLoading,setPerformanceDirectionLoading]=useState(false);
  const [performanceDirectionError,setPerformanceDirectionError]=useState("");
  const [actingIntensity,setActingIntensity]=useState(0.7);
  const [performanceStyle,setPerformanceStyle]=useState("conversational");
  const [blockingAction,setBlockingAction]=useState("walk");
  const [blockingDuration,setBlockingDuration]=useState(3);
  const [blockingResult,setBlockingResult]=useState(null);
  const [blockingLoading,setBlockingLoading]=useState(false);
  const [blockingError,setBlockingError]=useState("");
  const [choreoActorA,setChoreoActorA]=useState("Character A");
  const [choreoActorB,setChoreoActorB]=useState("Character B");
  const [choreoActionA,setChoreoActionA]=useState("idle");
  const [choreoActionB,setChoreoActionB]=useState("idle");
  const [choreoDialogue,setChoreoDialogue]=useState("We need to talk.");
  const [choreoSpeaker,setChoreoSpeaker]=useState("Character A");
  const [choreoResult,setChoreoResult]=useState(null);
  const [stageCharacters,setStageCharacters]=useState([]);
  const [stageActingTrack,setStageActingTrack]=useState(null);
  const publishStageAsset=(update)=>setStageCharacters(current=>{const currentAsset=current.find(item=>item.characterName===(typeof update==="function"?undefined:update?.characterName));const next=typeof update==="function"?update(currentAsset||{}):update;if(!next?.characterName||!next?.modelUrl)return current;return [...current.filter(item=>item.characterName!==next.characterName),next];});
  const [choreoLoading,setChoreoLoading]=useState(false);
  const [choreoError,setChoreoError]=useState("");
  const [choreoShot,setChoreoShot]=useState("two_shot");
  const [choreoPreviewTime,setChoreoPreviewTime]=useState(0);
  const [interactionReport,setInteractionReport]=useState(null);
  const [interactionEventsJson,setInteractionEventsJson]=useState("[]");
  const [interactionPropsJson,setInteractionPropsJson]=useState("[]");
  const [interactionSeparation,setInteractionSeparation]=useState(0.85);
  const [interactionLoading,setInteractionLoading]=useState(false);
  const [interactionError,setInteractionError]=useState("");
  const [cameraPath,setCameraPath]=useState(null);
  const [cameraMovement,setCameraMovement]=useState("dolly_in");
  const [cameraDuration,setCameraDuration]=useState(5);
  const [cameraStartFov,setCameraStartFov]=useState(42);
  const [cameraEndFov,setCameraEndFov]=useState(34);
  const [cameraFocusDistance,setCameraFocusDistance]=useState(6);
  const [cameraSafeFraming,setCameraSafeFraming]=useState(true);
  const [cameraLoading,setCameraLoading]=useState(false);
  const [cameraError,setCameraError]=useState("");


  const [repairTarget, setRepairTarget] = useState(null);
  const [repairProfileId, setRepairProfileId] = useState("");
  const [repairPrompt, setRepairPrompt] = useState("");
  const [repairDuration, setRepairDuration] = useState(5);
  const [repairLoading, setRepairLoading] = useState(false);
  const [repairError, setRepairError] = useState("");

  const [sceneCount, setSceneCount] = useState("12–16 scenes");
  const [sceneFocus, setSceneFocus] = useState("");
  const [sceneConstraints, setSceneConstraints] = useState("");
  const [sceneResult, setSceneResult] = useState(null);
  const [sceneLoading, setSceneLoading] = useState(false);
  const [sceneError, setSceneError] = useState("");
  useEffect(() => { writeProjectCache(activeProjectId, "scenes", scenes); }, [scenes, activeProjectId]);
  const [shotPlans,setShotPlans]=useState(()=>{try{return readProjectCache(localStorage.getItem("hifield-active-project"), "shot-plans", [])}catch{return[]}});
  const [shotResult,setShotResult]=useState(null),[shotLoading,setShotLoading]=useState(false),[shotError,setShotError]=useState("");
  const [shotStyle,setShotStyle]=useState("Cinematic naturalism"),[coverage,setCoverage]=useState("Balanced coverage");
  const [storyboardResult,setStoryboardResult]=useState(null),[storyboardLoading,setStoryboardLoading]=useState(false),[storyboardError,setStoryboardError]=useState("");
  const [storyboardArchive,setStoryboardArchive]=useState(()=>{try{return readProjectCache(localStorage.getItem("hifield-active-project"), "storyboards", [])}catch{return[]}});
  useEffect(()=>{writeProjectCache(activeProjectId,"shot-plans",shotPlans)},[shotPlans,activeProjectId]);
  useEffect(()=>{writeProjectCache(activeProjectId,"storyboards",storyboardArchive)},[storyboardArchive,activeProjectId]);




  const [mediaPrompt,setMediaPrompt]=useState("");
  const [mediaSize,setMediaSize]=useState("1536x1024");
  const [mediaQuality,setMediaQuality]=useState("medium");
  const [mediaAssets,setMediaAssets]=useState(()=>{try{return JSON.parse(localStorage.getItem("hifield-media-assets"))||[]}catch{return[]}});
  const [mediaLoading,setMediaLoading]=useState(false);
  const [mediaError,setMediaError]=useState("");
  useEffect(()=>{try{localStorage.setItem("hifield-media-assets",JSON.stringify(mediaAssets))}catch{}},[mediaAssets]);


  const [videoPrompt,setVideoPrompt]=useState("");
  const [videoDuration,setVideoDuration]=useState(5);
  const [videoRatio,setVideoRatio]=useState("16:9");
  const [videoImageUrl,setVideoImageUrl]=useState("");
  const [videoJobs,setVideoJobs]=useState(()=>{try{return JSON.parse(localStorage.getItem("hifield-video-jobs"))||[]}catch{return[]}});
  const [videoLoading,setVideoLoading]=useState(false);
  const [videoError,setVideoError]=useState("");
  const [videoRefreshing,setVideoRefreshing]=useState("");
  const [videoCostConsent,setVideoCostConsent]=useState(false);
  useEffect(()=>{try{localStorage.setItem("hifield-video-jobs",JSON.stringify(videoJobs))}catch{}},[videoJobs]);

  const [speechText,setSpeechText]=useState("");
  const [speechVoice,setSpeechVoice]=useState("coral");
  const [speechDirection,setSpeechDirection]=useState("Speak naturally with clear diction and cinematic emotional restraint.");
  const [speechLoading,setSpeechLoading]=useState(false);
  const [speechError,setSpeechError]=useState("");
  const [voiceAssets,setVoiceAssets]=useState(()=>{try{return JSON.parse(localStorage.getItem("hifield-voice-assets"))||[]}catch{return[]}});
  useEffect(()=>{try{localStorage.setItem("hifield-voice-assets",JSON.stringify(voiceAssets.filter(item=>!String(item.url||"").startsWith("blob:"))))}catch{}},[voiceAssets]);
  const [soundMood,setSoundMood]=useState("Cinematic, organic, emotionally restrained");
  const [soundFocus,setSoundFocus]=useState("Full film soundscape");
  const [soundResult,setSoundResult]=useState(()=>{try{return JSON.parse(localStorage.getItem("hifield-sound-plan"))||null}catch{return null}});
  const [soundLoading,setSoundLoading]=useState(false);
  const [soundError,setSoundError]=useState("");
  const [soundCues,setSoundCues]=useState(()=>{try{return JSON.parse(localStorage.getItem("hifield-sound-cues"))||[]}catch{return[]}});
  const [timeline,setTimeline]=useState(()=>{try{return readProjectCache(localStorage.getItem("hifield-active-project"), "timeline", [])}catch{return[]}});
  const [subtitleDraft,setSubtitleDraft]=useState("");
  const [selectedTimelineId,setSelectedTimelineId]=useState("");
  const [renderJob,setRenderJob]=useState(null);
  const [renderLoading,setRenderLoading]=useState(false);
  const [renderError,setRenderError]=useState("");
  const [renderPoll,setRenderPoll]=useState(false);
  const apiBase=(import.meta.env.VITE_HIFIELD_API_URL||"https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/,"");
  async function apiFetch(path, options = {}) {
    const { data: { session } } = await supabase.auth.getSession();
    const headers = new Headers(options.headers || {});
    if (supabase.supabaseKey) headers.set("apikey", supabase.supabaseKey);
    if (!session?.access_token) throw new Error("Sign in to access your Hifield project workspace.");
    headers.set("Authorization", "Bearer " + session.access_token);
    return fetch(apiBase + (path.startsWith("/") ? path : "/" + path), { ...options, headers });
  }
  useEffect(() => {
    if (!activeProjectId) { setContinuityFacts([]); return; }
    let cancelled = false;
    setContinuityLoading(true);
    apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/continuity")
      .then(response => { if (!response.ok) throw new Error("Could not load project canon."); return response.json(); })
      .then(records => { if (!cancelled) setContinuityFacts(Array.isArray(records) ? records : []); })
      .catch(error => { if (!cancelled) setContinuityError(error.message); })
      .finally(() => { if (!cancelled) setContinuityLoading(false); });
    return () => { cancelled = true; };
  }, [activeProjectId, apiBase]);

  useEffect(() => {
    if (!activeProjectId) { setVisualProfiles([]); setVisualChecks([]); return; }
    let cancelled = false;
    apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/visual-profiles")
      .then(r => { if (!r.ok) throw new Error("Could not load visual identity profiles."); return r.json(); })
      .then(rows => { if (!cancelled) setVisualProfiles(Array.isArray(rows) ? rows : []); })
      .catch(error => { if (!cancelled) setVisualProfileError(error.message); });
    apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/visual-checks")
      .then(r => { if (!r.ok) throw new Error("Could not load comparison history."); return r.json(); })
      .then(rows => { if (!cancelled) setVisualChecks(Array.isArray(rows) ? rows : []); })
      .catch(() => {});
    apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/video-continuity/scans")
      .then(r => { if (!r.ok) throw new Error("Could not load video continuity history."); return r.json(); })
      .then(rows => { if (!cancelled) setContinuityScanHistory(Array.isArray(rows) ? rows : []); })
      .catch(() => {});
    return () => { cancelled = true; };
  }, [activeProjectId, apiBase]);

  async function runAutomaticContinuityScan(e) {
    e.preventDefault();
    if (!activeProjectId) { setContinuityScanError("Select a saved project first."); return; }
    setContinuityScanLoading(true); setContinuityScanError(""); setContinuityScanResult(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/video-continuity/scan", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ video_url: continuityVideoUrl.trim(), sample_interval_seconds: Number(continuitySampleInterval), similarity_threshold: Number(continuityThreshold) })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Video continuity scan failed.");
      setContinuityScanResult(payload.report);
      setContinuityScanHistory(prev => [payload, ...prev.filter(x => x.scan_id !== payload.scan_id)]);
      setToast("Video continuity scan completed.");
    } catch (error) { setContinuityScanError(error.message || "Video continuity scan failed."); }
    finally { setContinuityScanLoading(false); }
  }


  async function runTemporalContinuityAnalysis() {
    if (!activeProjectId) { setTemporalError("Select a saved project first."); return; }
    if (!continuityVideoUrl.trim()) { setTemporalError("Enter a local Hifield video URL first."); return; }
    setTemporalLoading(true); setTemporalError(""); setTemporalAnalysis(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/temporal-continuity/evaluate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ video_url: continuityVideoUrl.trim() })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Temporal continuity analysis failed.");
      setTemporalAnalysis(payload);
      setToast("Temporal continuity analysis completed.");
    } catch (error) { setTemporalError(error.message || "Temporal analysis failed."); }
    finally { setTemporalLoading(false); }
  }

  async function runMotionTracking() {
    if (!activeProjectId) { setMotionTrackingError("Select a saved project first."); return; }
    if (!continuityVideoUrl.trim()) { setMotionTrackingError("Enter a local Hifield video URL first."); return; }
    setMotionTrackingLoading(true); setMotionTrackingError(""); setMotionTracking(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/motion-tracking/track", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ video_url: continuityVideoUrl.trim(), sample_fps: Number(motionTrackingFps), confidence: 0.35, max_frames: 300 })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Motion tracking failed.");
      setMotionTracking(payload);
      setToast("Motion tracking report saved.");
    } catch (error) { setMotionTrackingError(error.message || "Motion tracking failed."); }
    finally { setMotionTrackingLoading(false); }
  }

  async function runCharacterReidentification() {
    if (!activeProjectId) { setReidentificationError("Select a saved project first."); return; }
    setReidentificationLoading(true); setReidentificationError(""); setReidentification(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/character-reidentification/run", { method: "POST" });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Character re-identification failed.");
      setReidentification(payload);
      setToast("Cross-shot identity report generated.");
    } catch (error) { setReidentificationError(error.message || "Character re-identification failed."); }
    finally { setReidentificationLoading(false); }
  }

  async function runCharacterPerformance() {
    if (!activeProjectId) { setPerformanceError("Select a saved project first."); return; }
    if (!continuityVideoUrl.trim()) { setPerformanceError("Enter a local Hifield video URL first."); return; }
    setPerformanceLoading(true); setPerformanceError(""); setPerformanceReport(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/character-performance/analyze", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ video_url: continuityVideoUrl.trim(), sample_fps: Number(performanceFps), max_frames: 120, analyze_expressions: true })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Character performance analysis failed.");
      setPerformanceReport(payload); setToast("Character performance report generated.");
    } catch (error) { setPerformanceError(error.message || "Character performance analysis failed."); }
    finally { setPerformanceLoading(false); }
  }

  async function runMotionRetargeting() {
    if (!activeProjectId || !performanceReport?.performance_id) return;
    setRetargetLoading(true); setRetargetError(""); setRetargetResult(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/motion-retargeting/retarget", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ performance_id: performanceReport.performance_id, subject_index: Number(retargetSubject), target_proportions: {}, smoothing_window: Number(retargetSmoothing) })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Motion retargeting failed.");
      setRetargetResult(payload); setRetargetPreviewIndex(0); setToast("Reusable 2D animation data created.");
    } catch (error) { setRetargetError(error.message || "Motion retargeting failed."); }
    finally { setRetargetLoading(false); }
  }

  async function generateCharacterConcept() {
    if (!activeProjectId) { setCharacterCreatorError("Select a saved project first."); return; }
    if (characterCreatorDescription.trim().length < 8) { setCharacterCreatorError("Describe the character in at least 8 characters."); return; }
    setCharacterCreatorLoading(true); setCharacterCreatorError(""); setCharacterCreatorResult(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/character-creator/generate", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name: characterCreatorName.trim() || "New Character", description: characterCreatorDescription.trim(), visual_style: characterCreatorStyle, costume: characterCreatorCostume.trim(), color_palette: characterCreatorPalette.trim(), quality: "high" })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Character concept generation failed.");
      setCharacterCreatorResult(payload);
      setVisualProfiles(prev => [...prev.filter(item => item.profile_id !== payload.character.profile_id), payload.character]);
      setToast("Character concept created and saved to project identity profiles.");
    } catch (error) { setCharacterCreatorError(error.message || "Character concept generation failed."); }
    finally { setCharacterCreatorLoading(false); }
  }

  async function generateFacialAnimation() {
    if (!activeProjectId) { setFacialError("Select a saved project first."); return; }
    if (facialDialogue.trim().length < 1) { setFacialError("Enter the character dialogue first."); return; }
    setFacialLoading(true); setFacialError(""); setFacialAnimation(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/facial-animation/generate", {
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({
          character_name:rig3DName.trim() || characterCreatorName.trim() || "Hifield Character",
          dialogue:facialDialogue.trim(), duration_seconds:Number(facialDuration),
          fps:Number(facialFps), emotion:facialEmotion, delivery:facialDelivery
        })
      });
      const payload = await response.json().catch(()=>({}));
      if (!response.ok) throw new Error(payload.detail || "Facial animation generation failed.");
      setFacialAnimation(payload); setToast("Dialogue facial animation timeline generated.");
    } catch(error) { setFacialError(error.message || "Facial animation generation failed."); }
    finally { setFacialLoading(false); }
  }

  async function alignFacialAnimationToVoice() {
    if (!activeProjectId) { setAudioAlignError("Select a saved project first."); return; }
    const asset=voiceAssets.find(item=>item.id===facialVoiceAssetId);
    if (!asset?.url) { setAudioAlignError("Generate or select a voice asset in Voice Studio first."); return; }
    setAudioAlignLoading(true); setAudioAlignError(""); setAudioAlignedAnimation(null);
    try {
      const base=apiBase;
      const audioPath=asset.url.startsWith(base)?asset.url.slice(base.length):asset.url;
      const response=await fetch(base+"/api/v1/projects/"+encodeURIComponent(activeProjectId)+"/facial-animation/align-audio",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({character_name:rig3DName.trim()||characterCreatorName.trim()||"Hifield Character",audio_url:audioPath,fps:Number(facialFps),emotion:facialEmotion})
      });
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Audio alignment failed.");
      setAudioAlignedAnimation(payload);setToast("Facial keyframes aligned to voice audio.");
    } catch(error){setAudioAlignError(error.message||"Audio alignment failed.");}
    finally{setAudioAlignLoading(false);}
  }

  async function create3DCharacterRig() {
    if (!activeProjectId) { setRig3DError("Select a saved project first."); return; }
    setRig3DLoading(true); setRig3DError(""); setRig3DManifest(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/rigging-3d/create", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ character_name: rig3DName.trim() || "Hifield Character", dimensions: {} })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "3D rig generation failed.");
      setRig3DManifest(payload); setToast("Procedural 3D humanoid rig manifest created.");
    } catch (error) { setRig3DError(error.message || "3D rig generation failed."); }
    finally { setRig3DLoading(false); }
  }

  async function createCharacterMesh() {
    if (!activeProjectId || !rig3DManifest?.manifest_id) { setCharacterMeshError("Generate a 3D rig first."); return; }
    setCharacterMeshLoading(true); setCharacterMeshError(""); setCharacterMesh(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/character-mesh/create", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ rig_manifest_id: rig3DManifest.manifest_id, style: characterMeshStyle })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Character mesh generation failed.");
      setCharacterMesh(payload); setToast("Procedural character mesh manifest created.");
    } catch (error) { setCharacterMeshError(error.message || "Character mesh generation failed."); }
    finally { setCharacterMeshLoading(false); }
  }

  function prepareShotRepair(frame, comparison) {
    const profile = visualProfiles.find(item => item.profile_id === comparison.profile_id);
    setRepairTarget({ frame, comparison });
    setRepairProfileId(comparison.profile_id);
    setRepairPrompt("Regenerate this exact story moment as a clean cinematic shot. Preserve the scene action, camera framing, subject position, screen direction, environment, time of day and lighting. Correct visual continuity for " + comparison.entity_name + ". Do not introduce new characters, costume changes, props or background changes. Match approved identity notes: " + (profile?.description || "Use the approved project visual identity.") + ". Maintain realistic motion and stable composition.");
    setRepairError("");
  }

  async function submitShotRepair(e) {
    e.preventDefault();
    if (!activeProjectId || !repairTarget || !continuityScanResult) return;
    if (repairPrompt.trim().length < 8) { setRepairError("Add a clear shot direction before regenerating."); return; }
    setRepairLoading(true); setRepairError("");
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/shot-repairs", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          profile_id: repairProfileId, scan_id: continuityScanResult.scan_id,
          frame_index: repairTarget.frame.frame_index,
          timestamp_seconds: repairTarget.frame.timestamp_seconds,
          prompt: repairPrompt.trim(), duration_seconds: Number(repairDuration), aspect_ratio: "16:9"
        })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Could not submit shot repair.");
      setVideoJobs(prev => [{ ...payload, video_url: payload.video_url ? apiBase + payload.video_url : null, createdAt: new Date().toISOString(), repair_approved: false }, ...prev]);
      setToast("Replacement shot submitted. Review it before approval.");
      setRepairTarget(null);
    } catch (error) { setRepairError(error.message || "Shot repair submission failed."); }
    finally { setRepairLoading(false); }
  }

  function approveRepairToTimeline(job) {
    if (!job.video_url || job.status !== "succeeded" || !job.repair_context) return;
    const assetId = "repair-" + job.job_id;
    if (!timeline.some(clip => clip.assetId === assetId)) {
      const duration = Number(job.repair_context.duration_seconds || 5);
      const clip = {
        id: "clip-" + assetId, assetId, label: "Approved repair · " + (job.repair_context.profile_name || "replacement shot"),
        kind: "video", url: job.video_url, track: "V1",
        start: timeline.filter(item => (item.track || "V1") === "V1").reduce((n, item) => Math.max(n, item.start + (item.duration - item.trimIn - item.trimOut)), 0),
        duration, trimIn: 0, trimOut: 0, transition: "cut", volume: 100, fadeIn: 0, fadeOut: 0, subtitle: "",
        repair_context: job.repair_context
      };
      setTimeline(prev => [...prev, clip]);
    }
    setVideoJobs(prev => prev.map(item => item.job_id === job.job_id ? { ...item, repair_approved: true } : item));
    setToast("Replacement approved and added to Film Editor.");
  }

  async function createVisualProfile(e) {
    e.preventDefault();
    if (!activeProjectId) { setVisualProfileError("Create or select a saved project first."); return; }
    setVisualProfileLoading(true); setVisualProfileError("");
    try {
      const visual_attributes = visualProfileAttributes.trim() ? JSON.parse(visualProfileAttributes) : {};
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/visual-profiles", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ entity_type: visualProfileType, name: visualProfileName.trim(), description: visualProfileDescription.trim(), reference_image_url: visualProfileReference.trim(), visual_attributes })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Could not save identity profile.");
      setVisualProfiles(prev => [...prev, payload].sort((a,b) => a.entity_type.localeCompare(b.entity_type) || a.name.localeCompare(b.name)));
      setVisualProfileName(""); setVisualProfileDescription(""); setVisualProfileReference(""); setVisualProfileAttributes("");
      setToast("Visual identity profile saved to this project.");
    } catch (error) { setVisualProfileError(error.message || "Could not save identity profile."); }
    finally { setVisualProfileLoading(false); }
  }

  async function compareAgainstVisualProfile(profile) {
    if (!visualCandidateUrl.trim()) { setVisualError("Enter a candidate image URL first."); return; }
    setVisualLoading(true); setVisualError(""); setVisualResult(null);
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/visual-profiles/" + encodeURIComponent(profile.profile_id) + "/compare", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ candidate_image_url: visualCandidateUrl.trim() })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Visual identity comparison failed.");
      setVisualResult(payload.report);
      setSelectedVisualProfileId(profile.profile_id);
      setVisualChecks(prev => [payload, ...prev.filter(x => x.check_id !== payload.check_id)]);
    } catch (error) { setVisualError(error.message || "Visual identity comparison failed."); }
    finally { setVisualLoading(false); }
  }

  async function approveCandidateAsReference() {
    const profile = visualProfiles.find(item => item.profile_id === selectedVisualProfileId);
    if (!profile || !visualCandidateUrl.trim()) return;
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/visual-profiles/" + encodeURIComponent(profile.profile_id), {
        method: "PATCH", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reference_image_url: visualCandidateUrl.trim() })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Could not promote reference image.");
      setVisualProfiles(prev => prev.map(item => item.profile_id === payload.profile_id ? payload : item));
      setToast("Candidate approved as the new canonical reference.");
    } catch (error) { setVisualProfileError(error.message || "Could not promote reference image."); }
  }

  async function deleteVisualProfile(profile) {
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/visual-profiles/" + encodeURIComponent(profile.profile_id), { method: "DELETE" });
      if (!response.ok) throw new Error("Could not delete visual profile.");
      setVisualProfiles(prev => prev.filter(x => x.profile_id !== profile.profile_id));
      setVisualChecks(prev => prev.filter(x => x.profile_id !== profile.profile_id));
    } catch (error) { setVisualProfileError(error.message || "Could not delete profile."); }
  }

  async function compareVisualAssets(e) {
    e.preventDefault();
    setVisualLoading(true); setVisualError(""); setVisualResult(null);
    try {
      const response = await apiFetch("/api/v1/visual/compare", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reference_url: visualReferenceUrl.trim(), candidate_url: visualCandidateUrl.trim(), entity_name: visualEntityName.trim() || "Visual asset" })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Visual comparison failed.");
      setVisualResult(payload);
    } catch (error) { setVisualError(error.message || "Visual comparison failed."); }
    finally { setVisualLoading(false); }
  }

  async function addContinuityFact(e) {
    e.preventDefault();
    if (!activeProjectId) { setContinuityError("Create or select a saved project first."); return; }
    setContinuityLoading(true); setContinuityError("");
    try {
      let attributes = {};
      if (continuityAttributes.trim()) attributes = JSON.parse(continuityAttributes);
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/continuity", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ entity_type: continuityType, name: continuityName.trim(), canonical_description: continuityDescription.trim(), attributes, status: "canon", source: "manual" })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Could not add continuity fact.");
      setContinuityFacts(prev => [...prev, payload].sort((a,b) => a.entity_type.localeCompare(b.entity_type) || a.name.localeCompare(b.name)));
      setContinuityName(""); setContinuityDescription(""); setContinuityAttributes("");
      setToast("Canonical continuity fact saved.");
    } catch (error) { setContinuityError(error.message || "Could not save continuity fact."); }
    finally { setContinuityLoading(false); }
  }

  async function updateContinuityStatus(fact, status) {
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/continuity/" + fact.fact_id, {
        method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ status })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Could not update canon.");
      setContinuityFacts(prev => prev.map(item => item.fact_id === fact.fact_id ? payload : item));
    } catch (error) { setContinuityError(error.message || "Could not update continuity fact."); }
  }

  async function removeContinuityFact(fact) {
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/continuity/" + fact.fact_id, { method: "DELETE" });
      if (!response.ok) throw new Error("Could not remove continuity fact.");
      setContinuityFacts(prev => prev.filter(item => item.fact_id !== fact.fact_id));
    } catch (error) { setContinuityError(error.message || "Could not remove continuity fact."); }
  }

  useEffect(() => {
    let activeRequest = true;
    apiFetch("/api/v1/projects")
      .then(response => { if (!response.ok) throw new Error("Project service unavailable"); return response.json(); })
      .then(records => {
        const rows = Array.isArray(records) ? records : (records.projects || []);
        if (!activeRequest || !Array.isArray(rows)) return;
        setProjects(rows.map(record => ({
          id: record.project_id, title: record.title,
          genre: (record.genre || "Drama").toUpperCase(),
          updated: "Updated " + new Date(record.updated_at * 1000).toLocaleString(),
          progress: record.status === "completed" ? 100 : 5,
          status: (record.status || "development").replaceAll("-", " "),
          logline: record.description || "", tone: "violet",
          initials: record.title.split(/\\s+/).map(word => word[0]).slice(0, 2).join("").toUpperCase()
        })));
        const saved = localStorage.getItem("hifield-active-project");
        setActiveProjectId(rows.length ? (rows.some(item => item.project_id === saved) ? saved : rows[0].project_id) : "");
      })
      .catch(() => setWorkspaceSync("local"));
    return () => { activeRequest = false; };
  }, [apiBase]);

  useEffect(() => {
    if (!activeProjectId) { setWorkspaceProjectId(""); setWorkspaceReady(false); return; }
    localStorage.setItem("hifield-active-project", activeProjectId);
    let cancelled = false;
    setWorkspaceProjectId("");
    setWorkspaceReady(false);
    apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/workspace")
      .then(response => { if (!response.ok) throw new Error("Workspace unavailable"); return response.json(); })
      .then(({ workspace = {} }) => {
        if (cancelled) return;
        const cached = readProjectCache(activeProjectId, "workspace", {});
        const restored = { ...cached, ...workspace };
        setStoryPremise(restored.storyPremise || "");
        setStoryBrief(null);
        setStoryGenre(restored.storyGenre || "Science fiction");
        setStoryTone(restored.storyTone || "Atmospheric");
        setStoryFormat(restored.storyFormat || "Feature film");
        setEngineResult(restored.engineResult ?? null);
        setOutline(restored.outline ?? null);
        setCharacters(restored.characters || []);
        setWorlds(restored.worlds || []);
        setScenes(restored.scenes || []);
        setShotPlans(restored.shotPlans || []);
        setStoryboardArchive(restored.storyboardArchive || []);
        setMediaAssets(restored.mediaAssets || []);
        setVideoJobs(restored.videoJobs || []);
        setVoiceAssets(restored.voiceAssets || []);
        setSoundResult(restored.soundResult ?? null);
        setSoundCues(restored.soundCues || []);
        setTimeline(restored.timeline || []);
        setWorkspaceSync("synced");
        setWorkspaceProjectId(activeProjectId);
        setWorkspaceReady(true);
      })
      .catch(() => {
        if (cancelled) return;
        const cached = readProjectCache(activeProjectId, "workspace", {});
        setStoryPremise(cached.storyPremise || "");
        setStoryBrief(null);
        setStoryGenre(cached.storyGenre || "Science fiction");
        setStoryTone(cached.storyTone || "Atmospheric");
        setStoryFormat(cached.storyFormat || "Feature film");
        setEngineResult(cached.engineResult ?? null);
        setOutline(cached.outline ?? null);
        setCharacters(cached.characters || []);
        setWorlds(cached.worlds || []);
        setScenes(cached.scenes || []);
        setShotPlans(cached.shotPlans || []);
        setStoryboardArchive(cached.storyboardArchive || []);
        setMediaAssets(cached.mediaAssets || []);
        setVideoJobs(cached.videoJobs || []);
        setVoiceAssets(cached.voiceAssets || []);
        setSoundResult(cached.soundResult ?? null);
        setSoundCues(cached.soundCues || []);
        setTimeline(cached.timeline || []);
        setWorkspaceSync("local");
        setWorkspaceProjectId(activeProjectId);
        setWorkspaceReady(true);
      });
    return () => { cancelled = true; };
  }, [activeProjectId, apiBase]);

  useEffect(() => {
    // Do not write the previous project's in-memory state into a newly selected project.
    if (!activeProjectId || !workspaceReady || workspaceProjectId !== activeProjectId) return;
    const workspace = { storyPremise, storyGenre, storyTone, storyFormat, engineResult, outline, characters, worlds, scenes, shotPlans, storyboardArchive, mediaAssets, videoJobs, voiceAssets, soundResult, soundCues, timeline };
    const timer = window.setTimeout(async () => {
      writeProjectCache(activeProjectId, "workspace", workspace);
      try {
        const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/workspace", {
          method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify(workspace)
        });
        if (!response.ok) throw new Error("Project workspace save failed");
        setWorkspaceSync("synced");
      } catch { setWorkspaceSync("local"); }
    }, 900);
    return () => window.clearTimeout(timer);
  }, [activeProjectId, workspaceReady, workspaceProjectId, apiBase, storyPremise, storyGenre, storyTone, storyFormat, engineResult, outline, characters, worlds, scenes, shotPlans, storyboardArchive, mediaAssets, videoJobs, voiceAssets, soundResult, soundCues, timeline]);

  async function startFilmRender(){
    if(!timeline.some(c=>c.track==="V1"&&(c.kind==="video"||c.kind==="image"))){setRenderError("Add at least one video or image clip to the V1 track.");return;}
    setRenderLoading(true);setRenderError("");
    try{
      const edl={format:"HIFIELD_EDL_V1",title:engineResult?.working_title||projects[0]?.title||"Hifield Film",clips:timeline.map((c,i)=>({order:i+1,...c}))};
      const response=await apiFetch("/api/v1/render",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(edl)});
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Could not start film render.");
      setRenderJob(payload);setRenderPoll(true);setToast("Film render queued.");
    }catch(err){setRenderError(err.message||"Could not start film render.");}
    finally{setRenderLoading(false);}
  }
  useEffect(()=>{
    if(!renderPoll||!renderJob?.job_id||["succeeded","failed"].includes(renderJob.status))return;
    const timer=window.setInterval(async()=>{
      try{
        const response=await apiFetch("/api/v1/render/"+renderJob.job_id);
        const payload=await response.json();
        if(response.ok){setRenderJob(payload);if(["succeeded","failed"].includes(payload.status))setRenderPoll(false);}
      }catch{}
    },3000);
    return ()=>window.clearInterval(timer);
  },[renderPoll,renderJob?.job_id,renderJob?.status,apiBase]);

  useEffect(()=>{writeProjectCache(activeProjectId,"timeline",timeline)},[timeline,activeProjectId]);
  const timelineAssets=[
    ...videoJobs.filter(j=>j.status==="succeeded"&&(j.video_url||j.url)).map(j=>({id:"video-"+j.job_id,label:j.prompt||"Generated video",kind:"video",url:j.video_url||j.url,duration:Number(j.duration)||5,meta:"VIDEO LAB"})),
    ...voiceAssets.filter(a=>a.url).map(a=>({id:"voice-"+(a.id||a.createdAt),label:(a.text||"Voice take").slice(0,72),kind:"voice",url:a.url,duration:Math.max(1,Math.ceil((a.character_count||a.text?.length||80)/14)),meta:"VOICE STUDIO"})),
    ...mediaAssets.filter(a=>a.url).map(a=>({id:"image-"+(a.id||a.createdAt),label:a.prompt||"Generated still",kind:"image",url:a.url,duration:5,meta:"MEDIA LAB"}))
  ];
  const selectedTimelineClip=timeline.find(c=>c.id===selectedTimelineId)||null;
  function addTimelineAsset(asset){
    const clip={id:"clip-"+Date.now()+"-"+Math.random().toString(36).slice(2,7),assetId:asset.id,label:asset.label,kind:asset.kind,url:asset.url,track:asset.kind==="voice"?"A1":"V1",start:timeline.filter(c=>(c.track||"V1")===(asset.kind==="voice"?"A1":"V1")).reduce((n,c)=>Math.max(n,c.start+(c.duration-c.trimIn-c.trimOut)),0),duration:asset.duration,trimIn:0,trimOut:0,transition:"cut",volume:100,fadeIn:0,fadeOut:0,subtitle:""};
    setTimeline(prev=>[...prev,clip]);setSelectedTimelineId(clip.id);setToast("Asset added to timeline.");
  }
  function updateTimelineClip(id,patch){setTimeline(prev=>prev.map(c=>c.id===id?{...c,...patch}:c))}
  function moveTimelineClip(id,delta){setTimeline(prev=>{const index=prev.findIndex(c=>c.id===id);if(index<0)return prev;const track=prev[index].track||"V1",indices=prev.map((c,i)=>c.track===track?i:-1).filter(i=>i>=0),position=indices.indexOf(index),target=indices[position+delta];if(target===undefined)return prev;const copy=[...prev];[copy[index],copy[target]]=[copy[target],copy[index]];let elapsed={V1:0,A1:0};return copy.map(c=>{const lane=c.track||"V1",start=elapsed[lane];elapsed[lane]+=Math.max(0,c.duration-c.trimIn-c.trimOut);return {...c,start};});});}
  function exportTimeline(){
    const edl={format:"HIFIELD_EDL_V1",title:engineResult?.working_title||projects[0]?.title||"Untitled film",created_at:new Date().toISOString(),render_status:"edit_decision_list_only",tracks:["V1","A1"],clips:timeline.map((c,i)=>({order:i+1,...c,source_in:c.trimIn,source_out:c.duration-c.trimOut,visible_duration:Math.max(0,c.duration-c.trimIn-c.trimOut)})),sound_cues:soundCues.filter(c=>c.approved),notes:"This file describes the edit. It is not a rendered movie."};
    const blob=new Blob([JSON.stringify(edl,null,2)],{type:"application/json"}),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download="hifield-edit-decision-list.json";a.click();URL.revokeObjectURL(url);setToast("Edit decision list exported.");
  }

  useEffect(()=>{try{localStorage.setItem("hifield-sound-plan",JSON.stringify(soundResult))}catch{}},[soundResult]);
  useEffect(()=>{try{localStorage.setItem("hifield-sound-cues",JSON.stringify(soundCues))}catch{}},[soundCues]);


  const filtered = useMemo(() => projects.filter(p => p.title.toLowerCase().includes(query.toLowerCase())), [projects, query]);

  async function generateStoryPackage() {
    if (storyPremise.trim().length < 10) { setEngineError("Please describe your story in at least 10 characters."); return; }
    setEngineLoading(true); setEngineError(""); setEngineResult(null);
    try {
      const response = await apiFetch("/api/v1/story/package", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ premise: storyPremise.trim(), genre: storyGenre, format: storyFormat, tone: storyTone, target_audience: "General audience", language: "English", duration_minutes: storyFormat === "Short film" ? 15 : 100, creative_constraints: [], characters: [], include_screenplay_sample: true }) });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || `Engine request failed (${response.status}).`);
      setEngineResult(payload.content); writeProjectCache(activeProjectId, "engine-story", payload.content);
      setStoryBrief({ premise: storyPremise.trim(), genre: storyGenre, tone: storyTone, format: storyFormat });
      setToast("Hifield generated a story package.");
    } catch (error) { setEngineError(error.message || "Could not connect to Hifield Engine."); }
    finally { setEngineLoading(false); }
  }

  useEffect(() => {
    const aiBase = (import.meta.env.VITE_HIFIELD_AI_URL || "https://hifield-ai.haseeb54321riasat.workers.dev").replace(/\/$/, "");
    fetch(`${aiBase}/health`).then(r => r.ok ? r.json() : Promise.reject()).then(data => setEngineHealth(data.capabilities?.text ? "ready" : "offline")).catch(() => setEngineHealth("offline"));
  }, []);


  async function generateCharacterBible(e) {
    e.preventDefault();
    if (characterName.trim().length < 2) { setCharacterError("Enter a character name (at least 2 characters)."); return; }
    if (!storyPremise.trim() && !engineResult) { setCharacterError("Add a story premise in Story Architect first so the character fits your film."); return; }
    setCharacterLoading(true); setCharacterError(""); setCharacterResult(null);
    try {
      const base = (import.meta.env.VITE_HIFIELD_API_URL || "https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/, "");
      const brief = { premise: storyPremise.trim() || engineResult?.logline || engineResult?.working_title || "An original cinematic story.", genre: storyGenre, format: storyFormat, tone: storyTone, target_audience: "General audience", language: "English", duration_minutes: storyFormat === "Short film" ? 15 : 100, creative_constraints: ["Maintain a distinctive, original character identity.", "Avoid stereotypes and contradictory traits."] };
      const context = { project_id: activeProjectId, seed_character: { name: characterName.trim(), role: characterRole, goal: characterGoal.trim(), flaw: characterFlaw.trim(), backstory: characterBackstory.trim() }, visual_direction: characterStyle, existing_characters: characters, approved_story_package: engineResult || null, output_requirements: ["Create a detailed character bible.", "Include a stable visual identity prompt for image/reference-sheet generation.", "Define voice, emotional behaviour, relationships and arc.", "List immutable continuity locks and allowed changes.", "Do not claim any image or voice asset has been generated."] };
      const response = await fetch(base + "/api/v1/studio/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ task: "character_bible", brief, context }) });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Engine request failed (" + response.status + ").");
      setCharacterResult(payload.content);
      const created = (payload.content.characters || []).map((c, i) => ({ ...c, id: String(Date.now()) + "-" + i, savedAt: new Date().toISOString() }));
      if (created.length) setCharacters(prev => [...created, ...prev]);
      setToast("Character bible generated and saved.");
    } catch (error) { setCharacterError(error.message || "Could not generate the character bible."); }
    finally { setCharacterLoading(false); }
  }


  async function generateWorldBible(e) {
    e.preventDefault();
    if (worldName.trim().length < 2) { setWorldError("Give your world a name (at least 2 characters)."); return; }
    if (!storyPremise.trim() && !engineResult) { setWorldError("Create a story premise in Story Architect first so the world serves the story."); return; }
    setWorldLoading(true); setWorldError(""); setWorldResult(null);
    try {
      const base = (import.meta.env.VITE_HIFIELD_API_URL || "https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/, "");
      const brief = { premise: storyPremise.trim() || engineResult?.logline || engineResult?.working_title || "An original cinematic story.", genre: storyGenre, format: storyFormat, tone: storyTone, target_audience: "General audience", language: "English", duration_minutes: storyFormat === "Short film" ? 15 : 100, creative_constraints: ["Maintain coherent geography and internal world logic.", "Avoid generic fantasy or science-fiction tropes unless justified by the premise."] };
      const context = { project_id: activeProjectId, world_seed: { name: worldName.trim(), setting: worldSetting.trim(), era: worldEra, rules_and_limits: worldRules.trim(), culture_and_society: worldCulture.trim(), mood_and_visual_language: worldMood }, approved_story_package: engineResult || null, approved_characters: characters, output_requirements: ["Create a detailed world bible with geography, history, culture, social systems and world rules.", "Design distinct filmable locations with visual and sensory descriptions.", "Define props, symbols, visual motifs and continuity constraints.", "Make rules causally consistent and explain consequences when rules are broken.", "Include reusable location reference prompts.", "Do not claim any images or environments have been generated."] };
      const response = await fetch(base + "/api/v1/studio/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ task: "world_bible", brief, context }) });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Engine request failed (" + response.status + ").");
      setWorldResult(payload.content);
      const record = { id: String(Date.now()), name: payload.content.world_name || worldName.trim(), content: payload.content, savedAt: new Date().toISOString() };
      setWorlds(prev => [record, ...prev]);
      setToast("World bible generated and saved.");
    } catch (error) { setWorldError(error.message || "Could not generate the world bible."); }
    finally { setWorldLoading(false); }
  }

  async function generateSceneBreakdown(e) {
    e.preventDefault();
    if (!storyPremise.trim() && !engineResult) { setSceneError("Create a story premise in Story Architect first so scenes follow an approved story."); return; }
    setSceneLoading(true); setSceneError(""); setSceneResult(null);
    try {
      const base = (import.meta.env.VITE_HIFIELD_API_URL || "https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/, "");
      const brief = { premise: storyPremise.trim() || engineResult?.logline || engineResult?.working_title || "An original cinematic story.", genre: storyGenre, format: storyFormat, tone: storyTone, target_audience: "General audience", language: "English", duration_minutes: storyFormat === "Short film" ? 15 : 100, creative_constraints: ["Build a causally connected, filmable sequence.", "Every scene must change action, information, conflict or emotion."] };
      const context = { project_id: activeProjectId, scene_count_target: sceneCount, scene_focus: sceneFocus.trim(), production_constraints: sceneConstraints.trim(), approved_story_package: engineResult || null, approved_characters: characters, approved_worlds: worlds.map(w => w.content), output_requirements: ["Return a numbered scene breakdown with slugline, purpose, story beat, characters, action, conflict, emotional turn, entry and exit state, location, props and continuity notes.", "Maintain character and world continuity.", "Make scene transitions causal; avoid repetitive scenes.", "Include interior/exterior and time-of-day in every slugline.", "Do not claim media assets have been generated."] };
      const response = await fetch(base + "/api/v1/studio/run", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ task: "scene_breakdown", brief, context }) });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Engine request failed (" + response.status + ").");
      setSceneResult(payload.content);
      const record = { id: String(Date.now()), name: payload.content.title || engineResult?.working_title || "Scene breakdown", content: payload.content, savedAt: new Date().toISOString() };
      setScenes(prev => [record, ...prev]);
      setToast("Scene breakdown generated and saved.");
    } catch (error) { setSceneError(error.message || "Could not generate the scene breakdown."); }
    finally { setSceneLoading(false); }
  }


  async function generateShotPlan(e){
    e.preventDefault();const selected=sceneResult?.scenes?.length?sceneResult:scenes[0]?.content;
    if(!selected?.scenes?.length){setShotError("Generate a scene breakdown in Scene Planner first.");return;}
    setShotLoading(true);setShotError("");setShotResult(null);setStoryboardResult(null);
    try{
      const base=(import.meta.env.VITE_HIFIELD_API_URL||"https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/,"");
      const brief={premise:storyPremise.trim()||engineResult?.logline||engineResult?.working_title||"An original cinematic story.",genre:storyGenre,format:storyFormat,tone:storyTone,target_audience:"General audience",language:"English",duration_minutes:storyFormat==="Short film"?15:100,creative_constraints:["Preserve approved scene action and continuity.","Design practical coverage for generation and editing."]};
      const context={project_id:activeProjectId,approved_scene_breakdown:selected,approved_characters:characters,approved_worlds:worlds.map(w=>w.content),visual_style:shotStyle,coverage_strategy:coverage,output_requirements:["Create a numbered shootable shot list for every supplied scene.","Specify shot size, angle, camera movement, lens intent, composition, lighting, performance, duration, transition and continuity constraints.","Maintain screen direction, geography, eyelines, character appearance and lighting.","Do not claim media has been generated."]};
      const r=await fetch(base+"/api/v1/studio/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({task:"shot_design",brief,context})});const p=await r.json().catch(()=>({}));if(!r.ok)throw new Error(p.detail||"Shot design failed ("+r.status+").");
      setShotResult(p.content);setShotPlans(prev=>[{id:String(Date.now()),name:engineResult?.working_title||"Shot plan",content:p.content},...prev]);setToast("Shot plan generated and saved.");
    }catch(err){setShotError(err.message||"Could not generate shot plan.");}finally{setShotLoading(false);}
  }
  async function generateStoryboard(){
    const selected=shotResult?.shots?.length?shotResult:shotPlans[0]?.content;if(!selected?.shots?.length){setStoryboardError("Generate a shot plan first.");return;}
    setStoryboardLoading(true);setStoryboardError("");
    try{
      const base=(import.meta.env.VITE_HIFIELD_API_URL||"https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/,"");
      const brief={premise:storyPremise.trim()||engineResult?.logline||engineResult?.working_title||"An original cinematic story.",genre:storyGenre,format:storyFormat,tone:storyTone,target_audience:"General audience",language:"English",duration_minutes:storyFormat==="Short film"?15:100,creative_constraints:["Preserve approved shot design and character identity."]};
      const context={project_id:activeProjectId,approved_shot_plan:selected,approved_scene_breakdown:sceneResult||scenes[0]?.content||null,approved_characters:characters,approved_worlds:worlds.map(w=>w.content),visual_style:shotStyle,output_requirements:["Create storyboard frame prompts mapped to approved shot IDs.","Include frame ID, scene number, shot ID, detailed image prompt and composition.","Lock character appearance, costume, props, geography, screen direction, time of day and lighting.","Include negative constraints for identity drift and continuity errors.","Prompts are not rendered images."]};
      const r=await fetch(base+"/api/v1/studio/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({task:"storyboard_prompts",brief,context})});const p=await r.json().catch(()=>({}));if(!r.ok)throw new Error(p.detail||"Storyboard generation failed ("+r.status+").");
      setStoryboardResult(p.content);setStoryboardArchive(prev=>[{id:String(Date.now()),name:engineResult?.working_title||"Storyboard prompts",content:p.content},...prev]);setToast("Storyboard prompts generated and saved.");
    }catch(err){setStoryboardError(err.message||"Could not generate storyboard prompts.");}finally{setStoryboardLoading(false);}
  }


  async function getContinuityBrief(maxChars = 1800) {
    if (!activeProjectId) return "";
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/continuity/context");
      if (!response.ok) return "";
      const payload = await response.json();
      const facts = payload.canonical_facts || [];
      if (!facts.length) return "";
      const lines = facts.slice(0, 24).map(f => "- " + f.entity_type + " / " + f.name + ": " + f.canonical_description);
      return ("CANONICAL PROJECT CONTINUITY — preserve these approved facts; do not redesign or contradict them:\n" + lines.join("\n")).slice(0, maxChars);
    } catch { return ""; }
  }

  async function getVisualIdentityBrief(maxChars = 1600) {
    if (!activeProjectId) return "";
    try {
      const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/visual-profiles");
      if (!response.ok) return "";
      const profiles = (await response.json()).filter(item => item.status === "active");
      if (!profiles.length) return "";
      const lines = profiles.slice(0, 16).map(profile => "- " + profile.entity_type + " / " + profile.name + ": " + profile.description + " | attributes: " + JSON.stringify(profile.visual_attributes) + " | canonical reference: " + profile.reference_image_url);
      return ("CANONICAL VISUAL IDENTITY — preserve these approved visual designs and do not redesign them between shots:\n" + lines.join("\n")).slice(0, maxChars);
    } catch { return ""; }
  }

  async function persistGeneratedMedia(blob, filename, assetType, displayName) {
    if (!activeProjectId) return null;
    const { data: { user }, error: userError } = await supabase.auth.getUser();
    if (userError || !user) throw new Error("Sign in again before saving generated media.");
    const assetId = crypto.randomUUID();
    const safeName = filename.replace(/[^a-zA-Z0-9._-]/g, "_").slice(0, 160) || "generated-media";
    const storagePath = user.id + "/" + activeProjectId + "/" + assetId + "/" + safeName;
    const uploaded = await supabase.storage.from("hifield-assets").upload(storagePath, blob, { contentType: blob.type || "application/octet-stream", upsert: false });
    if (uploaded.error) throw new Error(uploaded.error.message || "Could not save generated media to private storage.");
    const response = await apiFetch("/api/v1/projects/" + encodeURIComponent(activeProjectId) + "/assets", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: displayName || filename, asset_type: assetType, media_url: storagePath, metadata: { storage_bucket: "hifield-assets", storage_path: storagePath, original_filename: filename, content_type: blob.type, size_bytes: blob.size, storage: "supabase-private", generated: true } }) });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) { await supabase.storage.from("hifield-assets").remove([storagePath]); throw new Error(payload.detail || payload.error || "Could not register generated media."); }
    const signed = await supabase.storage.from("hifield-assets").createSignedUrl(storagePath, 3600);
    return { ...payload, signed_url: signed.data?.signedUrl || null };
  }

  async function generateMediaImage(e){
    e.preventDefault();
    if(mediaPrompt.trim().length<8){setMediaError("Write a more descriptive image prompt.");return;}
    setMediaLoading(true);setMediaError("");
    try{
      const base=(import.meta.env.VITE_HIFIELD_API_URL||"https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/,"");
      const response=await fetch(base+"/api/v1/media/images",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({prompt:[mediaPrompt.trim(),await getContinuityBrief(1400),await getVisualIdentityBrief(1400)].filter(Boolean).join("\n\n").slice(0,3900),size:mediaSize,quality:mediaQuality})});
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Image generation failed ("+response.status+").");
      const dataUrl=payload.data_uri||payload.url;
      let stored=null;
      if(activeProjectId && dataUrl){const imageBlob=await (await fetch(dataUrl)).blob();stored=await persistGeneratedMedia(imageBlob,"hifield-generated-image.jpg","image",mediaPrompt.trim().slice(0,180));}
      const asset={...payload,url:stored?.signed_url||dataUrl,asset_id:stored?.asset_id||null,storage_path:stored?.media_url||null,createdAt:new Date().toISOString()};
      setMediaAssets(prev=>[asset,...prev]);setToast(stored?"Image generated and saved to permanent project storage.":"Image generated. Select a project to save it permanently.");
    }catch(err){setMediaError(err.message||"Could not generate image.");}
    finally{setMediaLoading(false);}
  }


  async function submitVideoGeneration(e){
    e.preventDefault();
    if(videoPrompt.trim().length<8){setVideoError("Write a descriptive video prompt.");return;}
    setVideoLoading(true);setVideoError("");
    try{
      const base=(import.meta.env.VITE_HIFIELD_API_URL||"https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/,"");
      if(!activeProjectId) throw new Error("Select or create a saved project before generating a video so the finished clip can be stored permanently.");
      const response=await fetch(base+"/api/v1/media/videos",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({project_id:activeProjectId,prompt:[videoPrompt.trim(),await getContinuityBrief(1400),await getVisualIdentityBrief(1400)].filter(Boolean).join("\n\n").slice(0,3900),duration_seconds:Number(videoDuration),aspect_ratio:videoRatio,image_url:videoImageUrl.trim()||null,confirm_provider_costs:videoCostConsent})});
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Could not submit video job ("+response.status+").");
      const resolvedVideoUrl=payload.video_url?new URL(payload.video_url,base).toString():null;
      setVideoJobs(prev=>[{...payload,video_url:resolvedVideoUrl,createdAt:new Date().toISOString()},...prev]);
      setToast("Video generation job submitted.");
    }catch(err){setVideoError(err.message||"Video generation request failed.");}
    finally{setVideoLoading(false);}
  }
  async function refreshVideoJob(jobId){
    setVideoRefreshing(jobId);setVideoError("");
    try{
      const base=(import.meta.env.VITE_HIFIELD_API_URL||"https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/,"");
      const response=await fetch(base+"/api/v1/media/videos/status",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({job_id:jobId})});
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Could not refresh video job.");
      const updated={...payload,video_url:payload.video_url?base+payload.video_url:null};
      const existing=videoJobs.find(job=>job.job_id===jobId);
      setVideoJobs(prev=>prev.map(job=>job.job_id===jobId?{...job,...updated}:job));
      if(payload.status==="succeeded" && existing?.repair_context && !existing.repair_evaluation && !existing.repair_evaluation_loading){
        setVideoJobs(prev=>prev.map(job=>job.job_id===jobId?{...job,repair_evaluation_loading:true}:job));
        try{
          const context=existing.repair_context;
          const evaluationResponse=await fetch(base+"/api/v1/projects/"+encodeURIComponent(context.project_id)+"/shot-repairs/evaluate",{
            method:"POST",headers:{"Content-Type":"application/json"},
            body:JSON.stringify({scan_id:context.scan_id,profile_id:context.profile_id,replacement_video_url:payload.video_url,neighbor_reference_urls:context.neighbor_reference_urls||[]})
          });
          const evaluation=await evaluationResponse.json().catch(()=>({}));
          if(!evaluationResponse.ok)throw new Error(evaluation.detail||"Automatic replacement comparison failed.");
          setVideoJobs(prev=>prev.map(job=>job.job_id===jobId?{...job,repair_evaluation:evaluation,repair_evaluation_loading:false}:job));
          setToast("Replacement generated and continuity screening completed. Review the comparison before approval.");
        }catch(evaluationError){
          setVideoJobs(prev=>prev.map(job=>job.job_id===jobId?{...job,repair_evaluation_error:evaluationError.message,repair_evaluation_loading:false}:job));
          setVideoError(evaluationError.message||"Replacement comparison failed.");
        }
      }else if(payload.status==="succeeded")setToast("Your video is ready.");
    }catch(err){setVideoError(err.message||"Could not refresh video job.");}
    finally{setVideoRefreshing("");}
  }

  useEffect(()=>{
    const pending=videoJobs.filter(job=>!["succeeded","failed","canceled"].includes(job.status)||(job.status==="succeeded"&&job.repair_context&&!job.repair_evaluation&&!job.repair_evaluation_loading&&!job.repair_evaluation_error));
    if(!pending.length)return;
    const timer=window.setInterval(()=>pending.forEach(job=>refreshVideoJob(job.job_id)),8000);
    return ()=>window.clearInterval(timer);
  },[videoJobs]);

  async function generateSpeech(e){
    e.preventDefault();
    if(!speechText.trim()){setSpeechError("Add dialogue or narration before generating.");return;}
    setSpeechLoading(true);setSpeechError("");
    try{
      const base=(import.meta.env.VITE_HIFIELD_API_URL||"https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/,"");
      const response=await fetch(base+"/api/v1/media/speech",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({text:speechText.trim(),voice:speechVoice,instructions:[speechDirection.trim(),await getContinuityBrief(650)].filter(Boolean).join(" ").slice(0,990)})});
      if(!response.ok){const payload=await response.json().catch(()=>({}));throw new Error(payload.error||payload.detail||"Speech generation failed ("+response.status+").");}
      const audioBlob=await response.blob();
      const stored=activeProjectId?await persistGeneratedMedia(audioBlob,"hifield-voice-"+crypto.randomUUID()+".mp3","audio",speechText.trim().slice(0,180)):null;
      const asset={id:stored?.asset_id||crypto.randomUUID(),url:stored?.signed_url||URL.createObjectURL(audioBlob),storage_path:stored?.media_url||null,provider:response.headers.get("X-Hifield-Provider")||"cloudflare-workers-ai",model:response.headers.get("X-Hifield-Model")||"@cf/deepgram/aura-2-en",format:"mp3",prompt:speechText.trim(),createdAt:new Date().toISOString()};
      setVoiceAssets(prev=>[asset,...prev]);setToast(stored?"Voice performance generated and saved to permanent project storage.":"Voice performance generated. Select a project to save it permanently.");
    }catch(err){setSpeechError(err.message||"Could not generate speech.");}
    finally{setSpeechLoading(false);}
  }


  async function directCharacterPerformance() {
    if (!activeProjectId) { setPerformanceDirectionError("Select a saved project first."); return; }
    const asset=voiceAssets.find(item=>item.id===facialVoiceAssetId);
    if (!asset?.url) { setPerformanceDirectionError("Select a generated Voice Studio asset first."); return; }
    setPerformanceDirectionLoading(true); setPerformanceDirectionError(""); setPerformanceDirection(null);
    try {
      const audioPath=asset.url.startsWith(apiBase)?asset.url.slice(apiBase.length):asset.url;
      const response=await apiFetch("/api/v1/projects/"+encodeURIComponent(activeProjectId)+"/performance-director/analyze",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({character_name:rig3DName.trim()||characterCreatorName.trim()||"Hifield Character",audio_url:audioPath,fps:Number(facialFps),acting_intensity:Number(actingIntensity),performance_style:performanceStyle})
      });
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Performance direction failed.");
      setPerformanceDirection(payload);setToast("Character performance direction generated.");
    } catch(error){setPerformanceDirectionError(error.message||"Performance direction failed.");}
    finally{setPerformanceDirectionLoading(false);}
  }


  async function generateActionBlocking(){
    if(!activeProjectId){setBlockingError("Select a saved project first.");return;}
    setBlockingLoading(true);setBlockingError("");setBlockingResult(null);
    try{
      const response=await apiFetch("/api/v1/projects/"+encodeURIComponent(activeProjectId)+"/action-blocking/generate",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({character_name:rig3DName.trim()||characterCreatorName.trim()||"Hifield Character",fps:Number(facialFps),segments:[{action:blockingAction,duration_seconds:Number(blockingDuration),intensity:0.85,distance_metres:1.2,angle_degrees:90}]})
      });
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Action blocking failed.");
      setBlockingResult(payload);setToast("Action blocking track generated.");
    }catch(error){setBlockingError(error.message||"Action blocking failed.");}
    finally{setBlockingLoading(false);}
  }


  async function generateChoreography(){
    if(!activeProjectId){setChoreoError("Select a saved project first.");return;}
    if(!choreoActorA.trim()||!choreoActorB.trim()||choreoActorA.trim().toLowerCase()===choreoActorB.trim().toLowerCase()){setChoreoError("Enter two different character names.");return;}
    setChoreoLoading(true);setChoreoError("");setChoreoResult(null);
    try{
      const response=await apiFetch("/api/v1/projects/"+encodeURIComponent(activeProjectId)+"/choreography/generate",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({
          fps:Number(facialFps),
          actors:[
            {name:choreoActorA.trim(),stage_x:-1.1,stage_z:0,facing_degrees:90,segments:[{action:choreoActionA,duration_seconds:5,intensity:0.8,distance_metres:0.7,angle_degrees:25}]},
            {name:choreoActorB.trim(),stage_x:1.1,stage_z:0,facing_degrees:-90,segments:[{action:choreoActionB,duration_seconds:5,intensity:0.8,distance_metres:0.7,angle_degrees:-25}]}
          ],
          dialogue:[{speaker:choreoSpeaker===choreoActorB.trim()?choreoActorB.trim():choreoActorA.trim(),text:choreoDialogue,start_seconds:0.5,duration_seconds:3,listener:choreoSpeaker===choreoActorB.trim()?choreoActorA.trim():choreoActorB.trim()}],
          camera:{shot_type:choreoShot,focal_length_mm:50,distance_metres:6}
        })
      });
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Choreography generation failed.");
      setChoreoResult(payload);setToast("Multi-character choreography generated.");
    }catch(error){setChoreoError(error.message||"Choreography generation failed.");}
    finally{setChoreoLoading(false);}
  }

  async function solveCharacterInteractions(){
    if(!activeProjectId){setInteractionError("Select a saved project first.");return;}
    if(!choreoResult){setInteractionError("Generate multi-character choreography first.");return;}
    setInteractionLoading(true);setInteractionError("");setInteractionReport(null);
    try{
      const events=JSON.parse(interactionEventsJson||"[]");
      const props=JSON.parse(interactionPropsJson||"[]");
      if(!Array.isArray(events)||!Array.isArray(props))throw new Error("Events and props must each be JSON arrays.");
      const response=await apiFetch("/api/v1/projects/"+encodeURIComponent(activeProjectId)+"/interaction/solve",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({choreography:choreoResult,events,props,minimum_actor_separation:Number(interactionSeparation)})
      });
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Interaction solve failed.");
      setInteractionReport(payload);setToast("Character interaction solve completed.");
    }catch(error){setInteractionError(error.message||"Interaction solve failed.");}
    finally{setInteractionLoading(false);}
  }

  async function generateCameraPath(){
    if(!activeProjectId){setCameraError("Select a saved project first.");return;}
    if(!choreoResult){setCameraError("Generate multi-character choreography first.");return;}
    setCameraLoading(true);setCameraError("");setCameraPath(null);
    try{
      const response=await apiFetch("/api/v1/projects/"+encodeURIComponent(activeProjectId)+"/camera-path/solve",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({choreography:choreoResult,movement:cameraMovement,duration_seconds:Number(cameraDuration),start_fov:Number(cameraStartFov),end_fov:Number(cameraEndFov),focus_distance:Number(cameraFocusDistance),safe_framing:cameraSafeFraming,aspect_ratio:16/9,frame_margin:0.08})
      });
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Camera path generation failed.");
      setCameraPath(payload);setToast("Cinematic camera path generated.");
    }catch(error){setCameraError(error.message||"Camera path generation failed.");}
    finally{setCameraLoading(false);}
  }

  async function saveManualCameraPath(path){
    if(!activeProjectId||!choreoResult){setCameraError("Select a saved project and generate choreography first.");return;}
    if(!path?.keyframes||path.keyframes.length<2){setCameraError("Capture at least two camera keyframes.");return;}
    if(Math.abs(Number(path.keyframes[0].time_seconds))>0.001||Math.abs(Number(path.keyframes[path.keyframes.length-1].time_seconds)-Number(path.duration_seconds))>0.01){
      setCameraError("Capture the first keyframe at 0 seconds and the final keyframe at the full scene duration.");
      return;
    }
    setCameraLoading(true);setCameraError("");
    try{
      const response=await apiFetch("/api/v1/projects/"+encodeURIComponent(activeProjectId)+"/camera-path/solve",{
        method:"POST",headers:{"Content-Type":"application/json"},
        body:JSON.stringify({choreography:choreoResult,camera_path:path})
      });
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Could not save the camera path.");
      setCameraPath(payload);setToast("Manual camera path saved to the project.");
    }catch(error){setCameraError(error.message||"Could not save the camera path.");}
    finally{setCameraLoading(false);}
  }

  async function generateSoundPlan(e){
    e.preventDefault();setSoundLoading(true);setSoundError("");
    try{
      const base=(import.meta.env.VITE_HIFIELD_API_URL||"https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/,"");
      const selectedScenes=sceneResult?.scenes?.length?sceneResult:scenes[0]?.content||null;
      const selectedShots=shotResult?.shots?.length?shotResult:shotPlans[0]?.content||null;
      const brief={premise:storyPremise.trim()||engineResult?.logline||engineResult?.working_title||"An original cinematic story.",genre:storyGenre,format:storyFormat,tone:storyTone,target_audience:"General audience",language:"English",duration_minutes:storyFormat==="Short film"?15:100,creative_constraints:["Create original music and sound concepts. Do not imitate named artists, composers or existing film scores.","Make cues editorially useful and tied to supplied scenes."]};
      const context={project_id:activeProjectId,sound_design_direction:soundMood,scope:soundFocus,approved_scenes:selectedScenes,approved_shot_design:selectedShots,character_voice_profiles:characters.map(c=>c.content||c),available_voice_assets:voiceAssets.map(a=>({id:a.id,voice:a.voice,text:a.text,format:a.format})),output_requirements:["Create a cue sheet with scene number, cue type (music, ambience, foley, sfx or silence), detailed original description, in/out points, intensity and mix notes.","Include recurring sonic motifs, instrumentation/palette, ambience layers, foley details, transitions and dialogue priority.","Provide separate original music-generation prompts and sound-effect-generation prompts when relevant.","Use cue identifiers that are unique and stable. Do not claim audio files were generated."]};
      const response=await fetch(base+"/api/v1/studio/run",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({task:"sound_plan",brief,context})});
      const payload=await response.json().catch(()=>({}));
      if(!response.ok)throw new Error(payload.detail||"Sound plan failed ("+response.status+").");
      const content=payload.content||{};
      const cues=(content.sound_cues||[]).map((cue,i)=>({...cue,id:cue.cue_id||"CUE-"+String(i+1).padStart(3,"0"),approved:false}));
      setSoundResult(content);setSoundCues(cues);setToast("Sound design plan generated.");
    }catch(err){setSoundError(err.message||"Could not generate sound plan.");}
    finally{setSoundLoading(false);}
  }

  async function createProject(e) {
    e.preventDefault();
    if (!projectTitle.trim()) return;
    const title = projectTitle.trim();
    const description = logline.trim();
    const localId = "local-" + (typeof crypto !== "undefined" && crypto.randomUUID ? crypto.randomUUID() : Date.now());
    let next = { id: localId, title, genre: genre.toUpperCase(), updated: "Saved on this device", progress: 5, status: "development", logline: description, tone: "violet", initials: title.split(/\\s+/).map(w => w[0]).slice(0,2).join("").toUpperCase() };
    let notice = "Project saved locally. Server sync is still pending.";
    const controller = new AbortController();
    const timeoutId = window.setTimeout(() => controller.abort(), 12000);
    try {
      const response = await apiFetch("/api/v1/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ title, description, genre, format: "Feature film", data: { origin: "Hifield Studio" } }),
        signal: controller.signal
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Project database unavailable");
      const serverId = payload.project_id || payload.project?.project_id || payload.id;
      if (!serverId) throw new Error("Server did not return a project ID");
      next = { ...next, id: serverId, updated: "Saved to project database" };
      notice = "Project created and saved to your account.";
    } catch (error) {
      notice = error?.name === "AbortError"
        ? "Server took too long. A local draft was saved; server sync is pending."
        : "A local draft was saved. Server sync failed: " + (error?.message || "unknown error");
    } finally {
      window.clearTimeout(timeoutId);
    }
    setProjects(prev => [next, ...prev.filter(project => String(project.id) !== String(next.id))]);
    setActiveProjectId(String(next.id));
    setShowCreate(false);
    setActive("My projects");
    setProjectTitle("");
    setLogline("");
    setToast(notice);
    window.setTimeout(() => setToast(""), 5000);
  }

  const pageTitle = active === "Overview" ? "Good afternoon, Haseeb." : active;
  const pageSubtitle = active === "Overview" ? "Your next story starts here. What are we making today?" : "Shape your next film, one creative decision at a time.";

  return (
    <div className="app-shell">
      <aside className={`sidebar ${showMobileNav ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark"><Clapperboard size={19} strokeWidth={2.2}/></div>
          <span>hifield<span className="brand-dot">.</span></span>
          <button className="icon-button mobile-close" onClick={() => setShowMobileNav(false)} aria-label="Close navigation"><X size={18}/></button>
        </div>
        <button className="workspace-switch">
          <div className="workspace-avatar">H</div>
          <span><b>Haseeb's Studio</b><small>Personal workspace</small></span>
          <ChevronDown size={15} className="muted"/>
        </button>
        <button className="new-project-button" onClick={() => setShowCreate(true)}><Plus size={17}/> New movie project <span>⌘ K</span></button>
        <nav className="main-nav">
          {navGroups.map(group => <div className="nav-group" key={group.label}>
            <div className="nav-label">{group.label}</div>
            {group.items.map(item => <button key={item.name} onClick={() => {setActive(item.name);setShowMobileNav(false);}} className={`nav-item ${active === item.name ? "active" : ""}`}><item.icon size={17}/>{item.name}{item.name === "Characters" && <span className="nav-count">{characters.length}</span>}{item.name === "Scene planner" && <span className="nav-count">{scenes.length}</span>}</button>)}
          </div>)}
        </nav>
        <div className="sidebar-bottom">
          <div className="usage-card">
            <div className="usage-top"><span>Studio capacity</span><span className="usage-value">Starter</span></div>
            <div className="usage-track"><span/></div>
            <p>Connect a generation provider to start rendering.</p>
            <button onClick={() => setToast("Provider connections will be added in a later phase.")}>Explore integrations <ArrowUpRight size={13}/></button>
          </div>
          <button className="nav-item"><HelpCircle size={17}/> Help & resources</button>
          <button className="nav-item" onClick={() => setActive("Settings")}><Settings2 size={17}/> Settings</button>
          <div className="profile-row"><div className="profile-avatar">HA</div><span><b>Haseeb A.</b><small>Studio owner</small></span><MoreHorizontal size={18} className="muted"/></div>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button className="icon-button mobile-menu" onClick={() => setShowMobileNav(true)} aria-label="Open navigation"><Menu size={19}/></button>
            <div className="breadcrumb">Studio <span>/</span> <b>{active}</b></div>
          </div>
          <div className="topbar-actions">
            <label className="project-context-select" title="Active film project"><span>PROJECT</span><select value={activeProjectId} onChange={e => setActiveProjectId(e.target.value)}><option value="">Local workspace</option>{projects.filter(project => typeof project.id === "string").map(project => <option key={project.id} value={project.id}>{project.title}</option>)}</select><i className={workspaceSync === "synced" ? "sync-online" : ""}/></label>
            <div className="search-box"><Search size={15}/><input value={query} onChange={e => setQuery(e.target.value)} placeholder="Search projects..." /><kbd>⌘ K</kbd></div>
            <button className="icon-button notification-button" aria-label="Notifications"><Bell size={18}/><i/></button>
            <div className="top-avatar">HA</div>
          </div>
        </header>

        <div className="content-wrap">
          <section className="welcome-row">
            <div><div className="eyebrow"><span className="eyebrow-line"/> YOUR CREATIVE WORKSPACE</div><h1>{pageTitle}</h1><p>{pageSubtitle}</p></div>
            <button className="primary-button" onClick={() => setShowCreate(true)}><Sparkles size={16}/> Create a movie <ArrowUpRight size={15}/></button>
          </section>

          {active === "Overview" ? <>
            <section className="hero-card">
              <div className="hero-copy">
                <div className="hero-tag"><WandSparkles size={13}/> THE AI FILM STUDIO</div>
                <h2>Turn your imagination<br/>into a <em>masterpiece.</em></h2>
                <p>Create original stories, shape cinematic worlds, and bring every scene to life — all inside one AI film studio.</p>
                <button className="hero-button" onClick={() => setShowCreate(true)}>Create your movie <ArrowUpRight size={15}/></button>
              </div>
              <div className="hero-art" aria-hidden="true"><div className="orbit orbit-one"/><div className="orbit orbit-two"/><div className="hero-core"><Film size={45}/></div><div className="floating-chip chip-top"><Sparkles size={13}/> Story to screen</div><div className="floating-chip chip-bottom"><Activity size={13}/> Your creative control</div><div className="art-glow"/></div>
              <div className="hero-index">01 <span>—</span> CREATE WITHOUT LIMITS</div>
            </section>

            <section className="stats-grid">
              <div className="stat-card"><div className="stat-icon purple"><Film size={17}/></div><div className="stat-label">Active projects</div><div className="stat-number">{projects.length}<span className="stat-note"> in your studio</span></div></div>
              <div className="stat-card"><div className="stat-icon orange"><Clock3 size={17}/></div><div className="stat-label">Production time</div><div className="stat-number">—<span className="stat-note"> tracked soon</span></div></div>
              <div className="stat-card"><div className="stat-icon green"><Zap size={17}/></div><div className="stat-label">Generation credits</div><div className="stat-number">—<span className="stat-note"> connect a provider</span></div></div>
            </section>

            <section className="section-heading"><div><div className="eyebrow">IN THE WORKS</div><h2>Your projects <span>{projects.length.toString().padStart(2,"0")}</span></h2></div><button className="text-button" onClick={() => setActive("My projects")}>View all projects <ArrowUpRight size={14}/></button></section>
            <section className="project-grid">
              {filtered.slice(0,3).map(project => <ProjectCard key={project.id} project={project} onOpen={() => { setActiveProjectId(String(project.id)); setActive("Story architect"); setToast(`Opening ${project.title}...`); }}/>)}
              <button className="add-project-card" onClick={() => setShowCreate(true)}><div className="add-circle"><Plus size={19}/></div><b>Create a new project</b><span>Start with an idea, build a film.</span></button>
            </section>

            <section className="bottom-grid">
              <div className="panel next-panel"><div className="panel-heading"><div><div className="eyebrow">YOUR NEXT MOVE</div><h3>Bring an idea to life</h3></div><div className="panel-icon"><Sparkles size={17}/></div></div><p>Start with a simple premise. Hifield will help you shape it into a story, then a production plan.</p><button className="outline-button" onClick={() => setShowCreate(true)}>Create from a prompt <ArrowUpRight size={14}/></button></div>
              <div className="panel pipeline-panel"><div className="panel-heading"><div><div className="eyebrow">THE WORKFLOW</div><h3>One studio. Every stage.</h3></div><Layers3 size={18} className="muted"/></div><div className="pipeline-list"><div><span className="pipeline-dot done"><Check size={10}/></span><b>Develop the story</b><small>Concept, script & dialogue</small></div><div><span className="pipeline-dot"/><b>Build your world</b><small>Characters & locations</small></div><div><span className="pipeline-dot"/><b>Direct the scenes</b><small>Shots, clips & sound</small></div><div><span className="pipeline-dot"/><b>Finish the film</b><small>Edit, mix & export</small></div></div></div>
            </section>
          </> : active === "My projects" ? <section className="projects-view"><div className="projects-toolbar"><div><h2>All projects</h2><p>Keep every story and production in one place.</p></div><button className="primary-button" onClick={() => setShowCreate(true)}><Plus size={16}/> New project</button></div><div className="project-grid">{filtered.map(project => <ProjectCard key={project.id} project={project} onOpen={() => { setActiveProjectId(String(project.id)); setActive("Story architect"); setToast(`Opening ${project.title}...`); }}/>) }<button className="add-project-card" onClick={() => setShowCreate(true)}><div className="add-circle"><Plus size={19}/></div><b>Create a new project</b><span>Start with an idea, build a film.</span></button></div></section> : active === "Story architect" && !screenplayMode ? <section className="story-workspace">
            <div className="story-intro"><div><div className="eyebrow">01 / STORY DEVELOPMENT</div><h2>Every great film begins with an idea.</h2><p>Shape the foundations of your story before moving into characters, scenes and production.</p></div><div className="story-orb"><BookOpen size={32}/></div></div>
            <div className="story-layout">
              <form className="story-form" onSubmit={e => {e.preventDefault();generateStoryPackage();}}>
                <div className="story-form-heading"><span>YOUR STORY DNA</span><span className="draft-pill">DRAFT WORKSPACE</span></div>
                <label>THE CORE IDEA<textarea required rows={6} value={storyPremise} onChange={e => setStoryPremise(e.target.value)} placeholder="What happens in your story? Describe the world, the conflict, or even a single image that sparked your imagination..."/></label>
                <div className="story-fields"><label>GENRE<select value={storyGenre} onChange={e => setStoryGenre(e.target.value)}><option>Science fiction</option><option>Action thriller</option><option>Fantasy</option><option>Drama</option><option>Horror</option><option>Adventure</option><option>Romance</option><option>Documentary</option></select></label><label>FORMAT<select value={storyFormat} onChange={e => setStoryFormat(e.target.value)}><option>Feature film</option><option>Short film</option><option>Series pilot</option><option>Mini-series</option></select></label></div>
                <label>STORY ATMOSPHERE<select value={storyTone} onChange={e => setStoryTone(e.target.value)}><option>Atmospheric</option><option>Dark and intense</option><option>Hopeful and uplifting</option><option>Mysterious</option><option>Epic and emotional</option><option>Grounded and realistic</option></select></label>
                <button className="primary-button story-submit" type="submit"><Sparkles size={16}/> Build story brief <ArrowUpRight size={15}/></button>
                <p className="story-note">This creates a structured local brief from your inputs. AI screenplay generation will be connected in a later engine phase.</p>
              </form>
              <div className="story-preview">
                <div className="story-preview-top"><div><div className="eyebrow">THE CREATIVE BLUEPRINT</div><h3>{storyBrief ? "Your story brief" : "Your story will take shape here"}</h3></div><span className="preview-number">01</span></div>
                {storyBrief ? <div className="brief-result"><div className="brief-tags"><span>{storyBrief.genre}</span><span>{storyBrief.format}</span><span>{storyBrief.tone}</span></div><h4>Premise</h4><p>{storyBrief.premise}</p><div className="brief-divider"/><h4>Development pillars</h4><div className="brief-pillar"><b>01 / THE WORLD</b><span>Define the rules, setting and visual identity of this story.</span></div><div className="brief-pillar"><b>02 / THE CENTRAL CONFLICT</b><span>Identify what stands in the protagonist's way and what is at stake.</span></div><div className="brief-pillar"><b>03 / THE EMOTIONAL JOURNEY</b><span>Decide how the lead character changes by the final scene.</span></div><div className="brief-divider"/><button className="outline-button" type="button" onClick={() => {setStoryBrief(null);setToast("Brief cleared.");}}>Clear brief</button></div> : <div className="story-placeholder"><div className="placeholder-mark"><WandSparkles size={24}/></div><p>Your premise, genre and creative direction will be gathered into a working brief here.</p><div className="placeholder-lines"><i/><i/><i/></div><span>READY WHEN YOU ARE</span></div>}
                <div className="story-preview-foot"><span><span className="status-dot"/> WORKSPACE READY</span><span>HIFIELD / STORY 001</span></div>\n                {engineResult && <div className="engine-output"><div className="engine-output-head"><div><div className="eyebrow">ENGINE OUTPUT</div><h3>{engineResult.working_title || "Generated story package"}</h3></div><button className="outline-button" type="button" onClick={() => { navigator.clipboard?.writeText(JSON.stringify(engineResult, null, 2)); setToast("Story package copied."); }}>Copy JSON</button></div><p className="engine-logline">{engineResult.logline}</p><div className="engine-output-scroll"><pre>{JSON.stringify(engineResult, null, 2)}</pre></div></div> }
                <button className="outline-button screenplay-launch" type="button" onClick={() => setScreenplayMode(v => !v)}><Film size={14}/>{screenplayMode ? "Back to story brief" : "Open screenplay room"} <ArrowUpRight size={13}/></button>
              </div>
            </div>
          </section> : active === "Story architect" && screenplayMode ? <section className="screenplay-workspace">
            <div className="screenplay-head"><div><div className="eyebrow">02 / SCREENPLAY DEVELOPMENT</div><h2>Build the story spine.</h2><p>Define the central dramatic engine, then create an editable three-act structure draft.</p></div><button className="outline-button" onClick={() => setScreenplayMode(false)}>Back to story DNA</button></div>
            <div className="screenplay-grid">
              <form className="story-form" onSubmit={e => {e.preventDefault();const data={title:storyBrief?.premise?.split(/[.!?]/)[0]?.slice(0,52)||"Untitled screenplay",genre:storyGenre,lead:leadName.trim(),goal:leadGoal.trim(),obstacle:mainObstacle.trim(),stakes:stakes.trim(),acts:[{name:"ACT I — THE SETUP",beats:[["Opening image",leadName+" lives in a world shaped by the central problem: "+storyPremise],["Inciting incident", "An unexpected event forces "+leadName+" to confront a new possibility: "+leadGoal],["Act I turn", "The choice becomes unavoidable. "+leadName+" commits to pursuing the goal, despite the risk."]]},{name:"ACT II — THE CONFRONTATION",beats:[["Rising complications","Progress toward "+leadGoal+" exposes a deeper challenge: "+mainObstacle],["Midpoint","A major revelation changes what "+leadName+" believes and raises the stakes: "+stakes],["Lowest point","The obstacle appears stronger than ever. The cost of failure becomes impossible to ignore."]]},{name:"ACT III — THE RESOLUTION",beats:[["Final plan","With a new understanding, "+leadName+" makes one final attempt to achieve the goal."],["Climax","The protagonist confronts "+mainObstacle+" and must choose what matters most."],["Final image","The consequences of the choice reveal how "+leadName+" and their world have changed."]]}]};setOutline(data);setToast("Three-act structure draft created.");}} className="story-form">
                <div className="story-form-heading"><span>CHARACTER & CONFLICT</span><span className="draft-pill">STRUCTURE INPUT</span></div>
                <label>PROTAGONIST<input required value={leadName} onChange={e=>setLeadName(e.target.value)} placeholder="Who carries this story?"/></label>
                <label>THEIR GOAL<input required value={leadGoal} onChange={e=>setLeadGoal(e.target.value)} placeholder="What do they desperately want?"/></label>
                <label>THE MAIN OBSTACLE<textarea required rows={3} value={mainObstacle} onChange={e=>setMainObstacle(e.target.value)} placeholder="Who or what stands in their way?"/></label>
                <label>WHAT IS AT STAKE?<textarea required rows={3} value={stakes} onChange={e=>setStakes(e.target.value)} placeholder="What happens if they fail?"/></label>
                <button className="primary-button story-submit" type="submit"><Sparkles size={16}/> Create three-act draft <ArrowUpRight size={15}/></button>
                <p className="story-note">This is a locally assembled, editable story-structure template, not AI-generated screenplay text. Connect a language model in the backend to enable full creative generation.</p>
              </form>
              <div className="outline-panel"><div className="story-preview-top"><div><div className="eyebrow">SCREENPLAY BLUEPRINT</div><h3>{outline ? outline.title : "Your act structure"}</h3></div><span className="preview-number">02</span></div>
                {outline ? <><div className="brief-tags"><span>{outline.genre}</span><span>THREE ACTS</span><span>EDITABLE DRAFT</span></div><div className="outline-summary"><b>{outline.lead}</b><p>Wants to {outline.goal}. The central obstacle: {outline.obstacle}. Stakes: {outline.stakes}.</p></div>{outline.acts.map((act,i)=><div className="act-block" key={act.name}><div className="act-title"><span>{act.name}</span><small>{String(i+1).padStart(2,"0")}</small></div>{act.beats.map(([name,desc],j)=><div className="beat-row" key={name}><b>{name}</b><p>{desc}</p></div>)}</div>)}<button className="outline-button" onClick={()=>{setOutline(null);localStorage.removeItem(projectCacheKey(activeProjectId, "screenplay"));}}>Clear structure</button></> : <div className="story-placeholder"><div className="placeholder-mark"><Film size={24}/></div><p>Complete the character and conflict fields to create a first-pass three-act structure.</p><span>SCREENPLAY ROOM / READY</span></div>}
              </div>
            </div>
          </section>
 : active === "Characters" ? <section className="characters-workspace">
            <div className="story-intro"><div><div className="eyebrow">03 / CHARACTER INTELLIGENCE</div><h2>Build characters who feel real.</h2><p>Create a cast bible with visual identity, psychology, voice direction and continuity rules that travel with every scene.</p></div><div className="story-orb"><Users size={32}/></div></div>
            <div className="character-layout">
              <form className="story-form" onSubmit={generateCharacterBible}>
                <div className="story-form-heading"><span>CHARACTER DNA</span><span className="draft-pill">ENGINE WORKFLOW</span></div>
                <label>CHARACTER NAME<input required minLength={2} value={characterName} onChange={e=>setCharacterName(e.target.value)} placeholder="e.g. Mara Voss"/></label>
                <label>STORY ROLE<select value={characterRole} onChange={e=>setCharacterRole(e.target.value)}><option>Protagonist</option><option>Antagonist</option><option>Supporting lead</option><option>Mentor</option><option>Ally</option><option>Comic relief</option><option>Ensemble character</option></select></label>
                <label>EXTERNAL GOAL<input value={characterGoal} onChange={e=>setCharacterGoal(e.target.value)} placeholder="What are they trying to achieve?"/></label>
                <label>FATAL FLAW / INNER CONFLICT<textarea rows={3} value={characterFlaw} onChange={e=>setCharacterFlaw(e.target.value)} placeholder="What belief or weakness holds them back?"/></label>
                <label>BACKSTORY<textarea rows={4} value={characterBackstory} onChange={e=>setCharacterBackstory(e.target.value)} placeholder="The experiences that shaped them..."/></label>
                <label>VISUAL DIRECTION<select value={characterStyle} onChange={e=>setCharacterStyle(e.target.value)}><option>Grounded cinematic realism</option><option>Stylized animation</option><option>Photorealistic science fiction</option><option>Mythic fantasy</option><option>Graphic novel aesthetic</option><option>Period drama authenticity</option></select></label>
                <button className="primary-button story-submit" type="submit" disabled={characterLoading}><Sparkles size={16}/>{characterLoading ? "Building character bible..." : "Generate character bible"} <ArrowUpRight size={15}/></button>
                <div className={"engine-status " + engineHealth}><i/>{engineHealth === "ready" ? "ENGINE CONNECTED" : engineHealth === "needs-key" ? "ENGINE ONLINE · PROVIDER KEY REQUIRED" : engineHealth === "offline" ? "ENGINE OFFLINE · START API SERVER" : "CHECKING ENGINE"}</div>
                {characterError && <div className="engine-error">{characterError}</div>}
                <p className="story-note">Uses the Hifield character_bible workflow. A configured language-model provider is required. This creates character specifications and reference prompts, not rendered images or voice recordings.</p>
              </form>
              <div className="character-results">
                <div className="story-preview-top"><div><div className="eyebrow">CAST & CONTINUITY</div><h3>Your character archive</h3></div><span className="preview-number">{String(characters.length).padStart(2,"0")}</span></div>
                {characters.length ? characters.map((c,i)=><article className="character-card" key={c.id || i}><div className="character-card-top"><div className="character-avatar">{(c.name || "C").slice(0,1).toUpperCase()}</div><div><h4>{c.name}</h4><span>{c.story_role || c.role || "Character"}</span></div></div><p>{c.arc || c.internal_need || c.external_goal || "Character profile saved."}</p><div className="character-tags">{(c.personality || []).slice(0,3).map(t=><span key={t}>{t}</span>)}</div><details><summary>Visual identity & continuity</summary><pre>{JSON.stringify({visual_identity:c.visual_identity,voice_profile:c.voice_profile,continuity_rules:c.continuity_rules},null,2)}</pre></details><button className="text-button character-remove" type="button" onClick={()=>setCharacters(prev=>prev.filter(x=>x.id!==c.id))}>Remove from archive</button></article>) : <div className="story-placeholder"><div className="placeholder-mark"><Users size={24}/></div><p>Your generated cast profiles will appear here and remain saved in this browser.</p><span>NO CHARACTERS SAVED YET</span></div>}
                {characterResult && <div className="engine-output"><div className="engine-output-head"><div><div className="eyebrow">LATEST ENGINE RESPONSE</div><h3>Character bible</h3></div><button className="outline-button" type="button" onClick={()=>{navigator.clipboard?.writeText(JSON.stringify(characterResult,null,2));setToast("Character bible copied.");}}>Copy JSON</button></div><div className="engine-output-scroll"><pre>{JSON.stringify(characterResult,null,2)}</pre></div></div>}
              </div>
            </div>
          </section>
 : active === "World builder" ? <section className="world-workspace">
            <div className="story-intro"><div><div className="eyebrow">04 / WORLD INTELLIGENCE</div><h2>Build a world with its own logic.</h2><p>Design places, cultures, history and visual rules. Hifield turns your story setting into a production-ready world bible.</p></div><div className="story-orb"><Layers3 size={32}/></div></div>
            <div className="world-layout">
              <form className="story-form" onSubmit={generateWorldBible}>
                <div className="story-form-heading"><span>WORLD DNA</span><span className="draft-pill">ENGINE WORKFLOW</span></div>
                <label>WORLD NAME<input required minLength={2} value={worldName} onChange={e=>setWorldName(e.target.value)} placeholder="e.g. The Shattered Meridian"/></label>
                <label>SETTING / GEOGRAPHY<textarea rows={3} value={worldSetting} onChange={e=>setWorldSetting(e.target.value)} placeholder="Where does this world exist? Describe its landscapes, climate and boundaries..."/></label>
                <label>ERA<select value={worldEra} onChange={e=>setWorldEra(e.target.value)}><option>Ancient / mythic</option><option>Historical period</option><option>Present day</option><option>Near future</option><option>Far future</option><option>Alternate timeline</option><option>Timeless / surreal</option></select></label>
                <label>WORLD RULES & LIMITS<textarea rows={4} value={worldRules} onChange={e=>setWorldRules(e.target.value)} placeholder="Technology, magic, ecology, resources, laws of nature — what is possible and what is forbidden?"/></label>
                <label>CULTURE & SOCIETY<textarea rows={3} value={worldCulture} onChange={e=>setWorldCulture(e.target.value)} placeholder="Beliefs, power structures, traditions, tensions and everyday life..."/></label>
                <label>MOOD & VISUAL LANGUAGE<select value={worldMood} onChange={e=>setWorldMood(e.target.value)}><option>Atmospheric and cinematic</option><option>Bleak and post-apocalyptic</option><option>Luminous and hopeful</option><option>Grand mythic scale</option><option>Grounded documentary realism</option><option>Surreal and dreamlike</option><option>Retro-futurist</option></select></label>
                <button className="primary-button story-submit" type="submit" disabled={worldLoading}><Sparkles size={16}/>{worldLoading ? "Building world bible..." : "Generate world bible"} <ArrowUpRight size={15}/></button>
                <div className={"engine-status " + engineHealth}><i/>{engineHealth === "ready" ? "ENGINE CONNECTED" : engineHealth === "needs-key" ? "ENGINE ONLINE · PROVIDER KEY REQUIRED" : engineHealth === "offline" ? "ENGINE OFFLINE · START API SERVER" : "CHECKING ENGINE"}</div>
                {worldError && <div className="engine-error">{worldError}</div>}
                <p className="story-note">Creates structured world specifications and location reference prompts. It does not render environment images or 3D assets yet.</p>
              </form>
              <div className="world-results">
                <div className="story-preview-top"><div><div className="eyebrow">WORLD ARCHIVE</div><h3>Worlds & locations</h3></div><span className="preview-number">{String(worlds.length).padStart(2,"0")}</span></div>
                {worlds.length ? worlds.map(w=><article className="world-card" key={w.id}><div className="world-card-head"><div><h4>{w.name}</h4><span>{(w.content.locations || []).length} LOCATIONS · WORLD BIBLE</span></div><button className="text-button" type="button" onClick={()=>setWorldResult(w.content)}>Open</button></div><p>{w.content.world_logline || "A world bible saved to your archive."}</p><details><summary>Explore world bible</summary><pre>{JSON.stringify(w.content,null,2)}</pre></details><button className="text-button world-remove" type="button" onClick={()=>setWorlds(prev=>prev.filter(x=>x.id!==w.id))}>Remove from archive</button></article>) : <div className="story-placeholder"><div className="placeholder-mark"><Layers3 size={24}/></div><p>Your generated worlds, locations and continuity rules will be collected here.</p><span>NO WORLDS SAVED YET</span></div>}
                {worldResult && <div className="engine-output"><div className="engine-output-head"><div><div className="eyebrow">LATEST ENGINE RESPONSE</div><h3>{worldResult.world_name || "World bible"}</h3></div><button className="outline-button" type="button" onClick={()=>{navigator.clipboard?.writeText(JSON.stringify(worldResult,null,2));setToast("World bible copied.");}}>Copy JSON</button></div><div className="engine-output-scroll"><pre>{JSON.stringify(worldResult,null,2)}</pre></div></div>}
              </div>
            </div>
          </section> : active === "Continuity" ? <section className="continuity-workspace">
            <div className="story-intro"><div><div className="eyebrow">06 / CONTINUITY INTELLIGENCE</div><h2>Protect the truth of your film.</h2><p>Build a canonical source of truth for character identity, costumes, props, locations, relationships and world rules. Creative workflows receive these approved facts as context.</p></div><div className="story-orb"><Activity size={32}/></div></div>
            {!activeProjectId && <div className="engine-error">Select a saved project from the top bar to create its continuity bible.</div>}
            <div className="continuity-layout">
              <form className="story-form" onSubmit={addContinuityFact}>
                <div className="story-form-heading"><span>CANONICAL FACT</span><span className="draft-pill">PROJECT MEMORY</span></div>
                <label>ENTITY TYPE<select value={continuityType} onChange={e=>setContinuityType(e.target.value)}><option value="character">Character</option><option value="location">Location</option><option value="prop">Prop</option><option value="costume">Costume</option><option value="vehicle">Vehicle</option><option value="creature">Creature</option><option value="world_rule">World rule</option><option value="relationship">Relationship</option><option value="other">Other</option></select></label>
                <label>NAME / IDENTIFIER<input required maxLength={160} value={continuityName} onChange={e=>setContinuityName(e.target.value)} placeholder="e.g. Mara Voss / The Signal Key"/></label>
                <label>CANONICAL DESCRIPTION<textarea required rows={5} maxLength={5000} value={continuityDescription} onChange={e=>setContinuityDescription(e.target.value)} placeholder="Describe what must remain true across every scene, image and clip..."/></label>
                <label>STRUCTURED ATTRIBUTES <span className="optional">OPTIONAL JSON</span><textarea rows={3} value={continuityAttributes} onChange={e=>setContinuityAttributes(e.target.value)} placeholder='{"costume":"charcoal coat","eye_color":"hazel"}'/></label>
                {continuityError && <div className="engine-error">{continuityError}</div>}
                <button className="primary-button story-submit" type="submit" disabled={continuityLoading || !activeProjectId}><Plus size={15}/>{continuityLoading ? "Saving canon..." : "Add canonical fact"}</button>
                <p className="story-note">Facts are saved to the selected project's database. Avoid storing temporary scene states as permanent canon; use scene-specific continuity notes for those.</p>
              </form>
              <div className="continuity-board">
                <div className="continuity-board-head"><div><span className="eyebrow">PROJECT CANON</span><h3>{projects.find(project=>project.id===activeProjectId)?.title || "No project selected"}</h3><p>{continuityFacts.filter(f=>f.status==="canon").length} approved facts · {continuityFacts.length} total records</p></div><select value={continuityFilter} onChange={e=>setContinuityFilter(e.target.value)}><option value="all">All statuses</option><option value="canon">Canon only</option><option value="proposed">Proposed</option><option value="retired">Retired</option></select></div>
                {continuityLoading && <div className="story-placeholder compact"><p>Loading project continuity...</p></div>}
                {!continuityLoading && continuityFacts.filter(f=>continuityFilter==="all"||f.status===continuityFilter).length===0 && <div className="story-placeholder compact"><p>No continuity facts yet. Add the first immutable detail to begin your film's canon.</p><span>CANON / EMPTY</span></div>}
                {continuityFacts.filter(f=>continuityFilter==="all"||f.status===continuityFilter).map(fact=><article className="continuity-fact" key={fact.fact_id}><div className="continuity-fact-top"><span>{fact.entity_type.replaceAll("_"," ")}</span><span className={"continuity-status status-"+fact.status}>{fact.status}</span></div><h3>{fact.name}</h3><p>{fact.canonical_description}</p>{Object.keys(fact.attributes||{}).length>0&&<pre>{JSON.stringify(fact.attributes,null,2)}</pre>}<div className="continuity-actions">{fact.status!=="canon"&&<button type="button" className="outline-button" onClick={()=>updateContinuityStatus(fact,"canon")}>Approve as canon</button>}{fact.status!=="proposed"&&<button type="button" className="outline-button" onClick={()=>updateContinuityStatus(fact,"proposed")}>Mark proposed</button>}{fact.status!=="retired"&&<button type="button" className="outline-button" onClick={()=>updateContinuityStatus(fact,"retired")}>Retire</button>}<button type="button" className="text-button" onClick={()=>removeContinuityFact(fact)}>Delete</button></div></article>)}
              </div>
            </div>
          </section> : active === "Visual consistency" ? <section className="visual-workspace">
            <div className="story-intro"><div><div className="eyebrow">07 / VISUAL CONSISTENCY ENGINE</div><h2>Catch visual drift before the edit.</h2><p>Compare a locked reference image against a new candidate for a character, costume, prop or location. Hifield scores low-level visual similarity and gives you a review signal.</p></div><div className="story-orb"><ScanSearch size={32}/></div></div>
            <div className="visual-identity-grid">
              <form className="story-form" onSubmit={createVisualProfile}>
                <div className="story-form-heading"><span>IDENTITY LIBRARY</span><span className="draft-pill">PROJECT CANON</span></div>
                <label>ENTITY TYPE<select value={visualProfileType} onChange={e=>setVisualProfileType(e.target.value)}><option value="character">Character</option><option value="costume">Costume</option><option value="prop">Prop</option><option value="location">Location</option><option value="vehicle">Vehicle</option><option value="creature">Creature</option><option value="other">Other</option></select></label>
                <label>PROFILE NAME<input required value={visualProfileName} onChange={e=>setVisualProfileName(e.target.value)} placeholder="e.g. Mara — canonical look"/></label>
                <label>IDENTITY NOTES<textarea value={visualProfileDescription} onChange={e=>setVisualProfileDescription(e.target.value)} placeholder="Face, hair, silhouette, costume, distinctive marks..." rows={3}/></label>
                <label>REFERENCE IMAGE URL<input required value={visualProfileReference} onChange={e=>setVisualProfileReference(e.target.value)} placeholder="/media/reference.png"/></label>
                <label>STRUCTURED VISUAL ATTRIBUTES (JSON)<textarea value={visualProfileAttributes} onChange={e=>setVisualProfileAttributes(e.target.value)} placeholder={'{"hair":"dark","coat":"charcoal","signature_prop":"silver ring"}'} rows={3}/></label>
                <button className="primary-button story-submit" type="submit" disabled={visualProfileLoading}><Plus size={16}/>{visualProfileLoading?"Saving profile...":"Save canonical identity"} <ArrowUpRight size={15}/></button>
                {visualProfileError&&<div className="engine-error">{visualProfileError}</div>}
                <p className="story-note">Profiles are saved to the active project. Reference images must already exist in Hifield's local /media library.</p>
              </form>
              <div className="visual-result-panel">
                <div className="story-preview-top"><div><div className="eyebrow">PROJECT IDENTITY LIBRARY</div><h3>Canonical references</h3></div><span className="preview-number">{visualProfiles.length}</span></div>
                {!activeProjectId ? <div className="story-placeholder compact"><p>Select a saved project to create identity profiles.</p></div> : visualProfiles.length===0 ? <div className="story-placeholder compact"><p>No visual identity profiles saved yet.</p><span>LIBRARY EMPTY</span></div> : <div className="visual-profile-list">{visualProfiles.map(profile=><article className="visual-profile-card" key={profile.profile_id}><img src={apiBase+profile.reference_image_url} alt={profile.name}/><div className="visual-profile-info"><span>{profile.entity_type.toUpperCase()} · V{profile.version}</span><b>{profile.name}</b><p>{profile.description||"No identity notes added."}</p><small>{profile.reference_image_url}</small></div><button className="text-button" type="button" onClick={()=>deleteVisualProfile(profile)}>Delete</button></article>)}</div>}
              </div>
            </div>
            <div className="visual-compare-layout">
              <form className="story-form" onSubmit={e=>{e.preventDefault();if(!visualProfiles.length)setVisualError("Save a canonical identity profile first.");else compareAgainstVisualProfile(visualProfiles[0]);}}>
                <div className="story-form-heading"><span>SHOT-TO-SHOT CHECK</span><span className="draft-pill">IDENTITY MATCH</span></div>
                <label>CANDIDATE IMAGE URL<input required value={visualCandidateUrl} onChange={e=>setVisualCandidateUrl(e.target.value)} placeholder="/media/new-shot.png"/></label>
                <div className="visual-profile-list">{visualProfiles.map(profile=><article className="visual-profile-card compact-profile" key={profile.profile_id}><img src={apiBase+profile.reference_image_url} alt={profile.name}/><div className="visual-profile-info"><b>{profile.name}</b><span>{profile.entity_type}</span></div><button className="outline-button" type="button" disabled={visualLoading} onClick={()=>compareAgainstVisualProfile(profile)}>Compare</button></article>)}</div>
                {visualError&&<div className="engine-error">{visualError}</div>}
                <p className="story-note">Choose the matching entity's profile to compare a new still against its canonical reference. The report is saved in project history.</p>
              </form>
              <div className="visual-result-panel">
                <div className="story-preview-top"><div><div className="eyebrow">CONSISTENCY REPORT</div><h3>{visualResult?.entity_name || "Awaiting comparison"}</h3></div><span className="preview-number">{visualResult ? visualResult.similarity_score+"%" : "—"}</span></div>
                {!visualResult ? <div className="story-placeholder compact"><p>Run a comparison to receive a similarity score, separate image signals and a review recommendation.</p><span>NO ANALYSIS YET</span></div> : <>
                  <div className={"visual-verdict verdict-"+visualResult.verdict}><b>{visualResult.verdict.replaceAll("_"," ").toUpperCase()}</b><p>{visualResult.guidance}</p></div>
                  <div className="visual-score"><div><span>Perceptual structure</span><b>{visualResult.perceptual_hash_similarity}%</b></div><div className="render-progress"><i style={{width:visualResult.perceptual_hash_similarity+"%"}}/></div></div>
                  <div className="visual-score"><div><span>Colour distribution</span><b>{visualResult.colour_distribution_similarity}%</b></div><div className="render-progress"><i style={{width:visualResult.colour_distribution_similarity+"%"}}/></div></div>
                  <div className="visual-method"><span>METHOD</span><p>{visualResult.method}</p><span>REVIEW NOTES</span><ul>{visualResult.limitations.map((item,i)=><li key={i}>{item}</li>)}</ul></div>
                  <div className="visual-result-actions"><button className="outline-button" type="button" onClick={()=>navigator.clipboard?.writeText(JSON.stringify(visualResult,null,2))}>Copy comparison report</button><button className="primary-button" type="button" disabled={!selectedVisualProfileId||!visualCandidateUrl.trim()} onClick={approveCandidateAsReference}>Approve candidate as new reference</button></div>
                </>}
                {visualChecks.length>0&&<div className="visual-method"><span>RECENT PROJECT CHECKS</span>{visualChecks.slice(0,8).map(check=><p key={check.check_id}>{new Date(check.created_at*1000).toLocaleString()} · {check.similarity_score}% · {check.verdict.replaceAll("_"," ")}</p>)}</div>}
              </div>
            </div>
            <div className="visual-result-panel video-supervisor-panel">
              <div className="story-preview-top"><div><div className="eyebrow">AUTOMATIC VIDEO CONTINUITY SUPERVISOR</div><h3>Inspect a completed clip</h3><p className="story-note">Extract representative frames and screen each against active project references.</p></div><span className="preview-number">{continuityScanHistory.length}</span></div>
              <form className="supervisor-form" onSubmit={runAutomaticContinuityScan}>
                <label>LOCAL VIDEO URL<input required value={continuityVideoUrl} onChange={e=>setContinuityVideoUrl(e.target.value)} placeholder="/media/videos/your-clip.mp4"/></label>
                <div className="supervisor-settings">
                  <label>FRAME INTERVAL<select value={continuitySampleInterval} onChange={e=>setContinuitySampleInterval(Number(e.target.value))}><option value={1}>Every 1 second</option><option value={2}>Every 2 seconds</option><option value={3}>Every 3 seconds</option><option value={5}>Every 5 seconds</option><option value={10}>Every 10 seconds</option></select></label>
                  <label>REVIEW THRESHOLD<select value={continuityThreshold} onChange={e=>setContinuityThreshold(Number(e.target.value))}><option value={55}>55% — sensitive</option><option value={65}>65% — balanced</option><option value={75}>75% — strict</option><option value={85}>85% — very strict</option></select></label>
                </div>
                <button className="primary-button story-submit" type="submit" disabled={continuityScanLoading||!visualProfiles.some(p=>p.status==="active")}><ScanSearch size={16}/>{continuityScanLoading?"Extracting and checking frames...":"Run automatic continuity scan"} <ArrowUpRight size={15}/></button>
                {continuityScanError&&<div className="engine-error">{continuityScanError}</div>}
                {!visualProfiles.some(p=>p.status==="active")&&<p className="story-note">Create at least one active identity profile before scanning.</p>}
              </form>
              <div className="supervisor-actions">
                <button className="outline-button" type="button" onClick={runTemporalContinuityAnalysis} disabled={temporalLoading||!visualProfiles.some(p=>p.status==="active")}>
                  <ScanSearch size={15}/>{temporalLoading?"Analyzing ordered frames...":"Run temporal continuity analysis"} <ArrowUpRight size={14}/>
                </button>
                {temporalError&&<div className="engine-error">{temporalError}</div>}
              </div>
              <div className="supervisor-actions motion-tracking-actions">
                <div className="story-preview-top"><div><div className="eyebrow">CHARACTER MOTION TRACKING ENGINE</div><h3>Track subjects through the clip</h3><p className="story-note">YOLO detection + ByteTrack assigns clip-local track IDs and records normalized bounding boxes and screen-space trajectories.</p></div></div>
                <label>TRACKING DENSITY<select value={motionTrackingFps} onChange={e=>setMotionTrackingFps(Number(e.target.value))}><option value={1}>1 sample / second</option><option value={2}>2 samples / second</option><option value={3}>3 samples / second</option><option value={5}>5 samples / second</option></select></label>
                <button className="outline-button" type="button" onClick={runMotionTracking} disabled={motionTrackingLoading||!continuityVideoUrl.trim()||!activeProjectId}><ScanSearch size={15}/>{motionTrackingLoading?"Detecting and tracking subjects...":"Run character motion tracking"} <ArrowUpRight size={14}/></button>
                {motionTrackingError&&<div className="engine-error">{motionTrackingError}</div>}
                {motionTracking&&<div className="supervisor-report"><div className="supervisor-summary"><div><span>OBJECT TRACKS</span><b>{motionTracking.objects_tracked}</b></div><div><span>FRAMES</span><b>{motionTracking.frames_sampled}</b></div><div><span>TRACKER</span><b>{motionTracking.tracker}</b></div></div>
                  <p>{motionTracking.model} · {motionTracking.sampling_fps} samples/sec · {motionTracking.duration_seconds}s clip</p>
                  {(motionTracking.tracks||[]).map(track=><article className="supervisor-frame" key={track.track_id}><div><b>{track.class_name} · Track #{track.track_id}</b><span>{track.summary.first_seen_seconds.toFixed(1)}s–{track.summary.last_seen_seconds.toFixed(1)}s · {track.summary.observations} observations</span><small>Screen displacement: X {track.summary.net_displacement_normalized[0]} · Y {track.summary.net_displacement_normalized[1]}</small><small>First box: {track.summary.first_bbox.join(", ")}</small><small>Last box: {track.summary.last_bbox.join(", ")}</small></div></article>)}
                  <a className="text-button" href={apiBase+motionTracking.report_url} target="_blank" rel="noreferrer">Open saved tracking JSON report</a><p className="story-note">{(motionTracking.limitations||[]).join(" ")}</p>
                </div>}
                <div className="supervisor-actions reidentification-panel">
                  <div className="eyebrow">CROSS-SHOT CHARACTER RE-IDENTIFICATION</div>
                  <h3>Link tracked subjects to canonical characters</h3>
                  <p className="story-note">Compares representative crops from saved tracking reports against approved character identity profiles. Run tracking on each shot or clip first.</p>
                  <button className="outline-button" type="button" onClick={runCharacterReidentification} disabled={reidentificationLoading||!activeProjectId}><Users size={15}/>{reidentificationLoading?"Comparing character references...":"Identify characters across shots"} <ArrowUpRight size={14}/></button>
                  {reidentificationError&&<div className="engine-error">{reidentificationError}</div>}
                  {reidentification&&<div className="supervisor-report">
                    <div className="supervisor-summary"><div><span>TRACKS CHECKED</span><b>{reidentification.tracks_considered}</b></div><div><span>LIKELY LINKS</span><b>{reidentification.assignments?.length||0}</b></div><div><span>NEEDS REVIEW</span><b>{reidentification.needs_review?.length||0}</b></div></div>
                    {(reidentification.assignments||[]).map((item,i)=><article className="supervisor-frame" key={item.tracking_id+"-"+item.track_id}><div><b>{item.assigned_character} · {item.class_name} #{item.track_id}</b><span>{item.confidence}% match · {item.first_seen_seconds}s–{item.last_seen_seconds}s</span><small>Source tracking run: {item.tracking_id}</small><small>{item.note||"Suggested link — human approval required."}</small></div></article>)}
                    {(reidentification.needs_review||[]).map((item,i)=><article className="supervisor-frame" key={"review-"+item.tracking_id+"-"+item.track_id}><div><b>Unassigned · {item.class_name} #{item.track_id}</b><span>{item.note}</span>{(item.profile_comparisons||[]).slice(0,3).map(p=><small key={p.profile_id}>{p.character_name}: {p.confidence}% · {p.verdict}</small>)}</div></article>)}
                    <a className="text-button" href={apiBase+reidentification.report_url} target="_blank" rel="noreferrer">Open identity report</a>
                    <p className="story-note">{(reidentification.limitations||[]).join(" ")}</p>
                  </div>}
                </div>
                <div className="supervisor-actions character-creator-panel">
                  <div className="eyebrow">HIFIELD ADVANCED CHARACTER CREATOR</div>
                  <h3>Design a character identity</h3>
                  <p className="story-note">Generate a multi-view character concept sheet and save it as the canonical visual identity reference for this project.</p>
                  <div className="character-creator-grid">
                    <label>CHARACTER NAME<input value={characterCreatorName} onChange={e=>setCharacterCreatorName(e.target.value)} maxLength={120} placeholder="e.g. Arin Vale"/></label>
                    <label>VISUAL STYLE<select value={characterCreatorStyle} onChange={e=>setCharacterCreatorStyle(e.target.value)}><option>cinematic realism</option><option>stylized animation</option><option>anime</option><option>graphic novel</option><option>fantasy concept art</option></select></label>
                    <label className="creator-wide">CHARACTER DESCRIPTION<textarea value={characterCreatorDescription} onChange={e=>setCharacterCreatorDescription(e.target.value)} maxLength={1800} rows={4} placeholder="Describe face, build, hair, distinctive features and overall presence..."/></label>
                    <label>COSTUME / ACCESSORIES<input value={characterCreatorCostume} onChange={e=>setCharacterCreatorCostume(e.target.value)} maxLength={600} placeholder="Clothing, materials, accessories"/></label>
                    <label>COLOR PALETTE<input value={characterCreatorPalette} onChange={e=>setCharacterCreatorPalette(e.target.value)} maxLength={240} placeholder="e.g. charcoal, copper, ivory"/></label>
                  </div>
                  <button className="outline-button" type="button" onClick={generateCharacterConcept} disabled={characterCreatorLoading||!activeProjectId}>{characterCreatorLoading?"Generating character concept...":"Generate character turnaround"} <ArrowUpRight size={14}/></button>
                  {characterCreatorError&&<div className="engine-error">{characterCreatorError}</div>}
                  {characterCreatorResult&&<div className="supervisor-report">
                    <div className="supervisor-summary"><div><span>IDENTITY</span><b>SAVED</b></div><div><span>VIEWS</span><b>TURNAROUND</b></div><div><span>PROFILE</span><b>{characterCreatorResult.character.version}</b></div></div>
                    <img className="character-concept-image" src={apiBase+characterCreatorResult.image.url} alt={characterCreatorResult.character.name+" character turnaround concept"}/>
                    <p>{characterCreatorResult.character.name} · canonical visual identity reference saved to this project.</p>
                    <div className="animation-export-links"><a className="text-button" href={apiBase+characterCreatorResult.image.url} target="_blank" rel="noreferrer">Open character concept image</a></div>
                    <p className="story-note">{(characterCreatorResult.limitations||[]).join(" ")}</p>
                  </div>}
                </div>
                <div className="supervisor-actions rigging-3d-panel">
                  <div className="eyebrow">HIFIELD 3D CHARACTER RIGGING ENGINE</div>
                  <h3>Build a reusable humanoid skeleton</h3>
                  <p className="story-note">Generate a proportion-aware 3D rest-pose rig manifest with a named bone hierarchy, starter joint limits and COCO-17 source-joint mapping.</p>
                  <label>CHARACTER / RIG NAME<input value={rig3DName} onChange={e=>setRig3DName(e.target.value)} maxLength={120} placeholder="Character name"/></label>
                  <button className="outline-button" type="button" onClick={create3DCharacterRig} disabled={rig3DLoading||!activeProjectId}>{rig3DLoading?"Building 3D rig...":"Generate 3D humanoid rig"} <ArrowUpRight size={14}/></button>
                  {rig3DError&&<div className="engine-error">{rig3DError}</div>}
                  {rig3DManifest&&<div className="supervisor-report">
                    <div className="supervisor-summary"><div><span>BONES</span><b>{rig3DManifest.bone_count}</b></div><div><span>COORDINATES</span><b>3D / Y-UP</b></div><div><span>FORMAT</span><b>HUMANOID V1</b></div></div>
                    <p>{rig3DManifest.character_name} · right-handed coordinates · metre units · A-pose approximation.</p>
                    <div className="rig-bone-list">{(rig3DManifest.bones||[]).map(bone=><span key={bone.name}>{bone.name} <small>{bone.kind}</small></span>)}</div>
                    <div className="animation-export-links"><a className="text-button" href={apiBase+rig3DManifest.manifest_url} target="_blank" rel="noreferrer">Download 3D rig manifest JSON</a><a className="text-button" href="https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_rig_import.py" target="_blank" rel="noreferrer">Get Blender 3D rig importer</a></div>
                    <p className="story-note">{(rig3DManifest.limitations||[]).join(" ")}</p>
                  </div>}
                  <div className="mesh-builder">
                    <div className="eyebrow">PROCEDURAL CHARACTER MESH & SKINNING</div>
                    <h3>Build a 3D character blockout</h3>
                    <p className="story-note">Create bone-aligned mesh segments and a Blender armature-binding manifest from the rig above.</p>
                    <label>MESH STYLE<select value={characterMeshStyle} onChange={e=>setCharacterMeshStyle(e.target.value)}><option value="cinematic_stylized">Cinematic stylized</option><option value="realistic_blockout">Realistic blockout</option><option value="toon">Toon</option></select></label>
                    <button className="outline-button" type="button" onClick={createCharacterMesh} disabled={characterMeshLoading||!rig3DManifest}>{characterMeshLoading?"Building character mesh...":"Generate character mesh blockout"} <ArrowUpRight size={14}/></button>
                    {characterMeshError&&<div className="engine-error">{characterMeshError}</div>}
                    {characterMesh&&<div className="supervisor-report">
                      <div className="supervisor-summary"><div><span>MESH PARTS</span><b>{characterMesh.part_count}</b></div><div><span>BINDING</span><b>ARMATURE</b></div><div><span>STYLE</span><b>{characterMesh.style}</b></div></div>
                      <p>{characterMesh.character_name} · per-segment vertex groups · Armature modifiers.</p>
                      <div className="animation-export-links"><a className="text-button" href={apiBase+characterMesh.mesh_manifest_url} target="_blank" rel="noreferrer">Download character mesh manifest</a><a className="text-button" href="https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_character_import.py" target="_blank" rel="noreferrer">Get Blender character builder</a><a className="text-button" href="https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_character_reconstruct.py" target="_blank" rel="noreferrer">Get unified mesh + auto-skinning builder</a></div>
                      <p className="story-note">{(characterMesh.limitations||[]).join(" ")}</p>
                    </div>}
                  </div>
                </div>
                <div className="supervisor-actions facial-animation-panel">
                  <div className="eyebrow">FACIAL PERFORMANCE & LIP SYNC</div>
                  <h3>Animate dialogue and expressions</h3>
                  <p className="story-note">Create a timed viseme and expression track from dialogue, then apply its shape-key animation to a reconstructed Blender character.</p>
                  <label>CHARACTER DIALOGUE<textarea value={facialDialogue} onChange={e=>setFacialDialogue(e.target.value)} rows={4} maxLength={4000} placeholder="Type the exact line spoken by the character..."/></label>
                  <div className="character-creator-grid">
                    <label>DURATION (SECONDS)<input type="number" min="0.5" max="120" step="0.5" value={facialDuration} onChange={e=>setFacialDuration(e.target.value)}/></label>
                    <label>ANIMATION FPS<select value={facialFps} onChange={e=>setFacialFps(Number(e.target.value))}><option value={12}>12 FPS</option><option value={24}>24 FPS</option><option value={30}>30 FPS</option></select></label>
                    <label>EXPRESSION<select value={facialEmotion} onChange={e=>setFacialEmotion(e.target.value)}><option value="neutral">Neutral</option><option value="happy">Happy</option><option value="sad">Sad</option><option value="angry">Angry</option><option value="fearful">Fearful</option><option value="surprised">Surprised</option></select></label>
                    <label>DELIVERY<select value={facialDelivery} onChange={e=>setFacialDelivery(e.target.value)}><option value="natural">Natural</option><option value="whisper">Whisper</option><option value="projected">Projected</option><option value="shout">Shout</option><option value="singing">Singing</option></select></label>
                  </div>
                  <label>GENERATED VOICE ASSET<select value={facialVoiceAssetId} onChange={e=>setFacialVoiceAssetId(e.target.value)}><option value="">Select a voice asset from Voice Studio</option>{voiceAssets.map(asset=><option key={asset.id} value={asset.id}>{asset.text?.slice(0,72)||asset.id} · {asset.voice||"voice"}</option>)}</select></label>
                  <button className="outline-button" type="button" onClick={alignFacialAnimationToVoice} disabled={audioAlignLoading||!activeProjectId||!voiceAssets.length}>{audioAlignLoading?"Aligning voice timestamps...":"Align animation to generated voice audio"} <ArrowUpRight size={14}/></button>
                  {audioAlignError&&<div className="engine-error">{audioAlignError}</div>}
                  <div className="performance-director-controls">
                    <label>ACTING INTENSITY <span>{Number(actingIntensity).toFixed(2)}×</span><input type="range" min="0.25" max="1.5" step="0.05" value={actingIntensity} onChange={e=>setActingIntensity(Number(e.target.value))}/></label>
                    <label>PERFORMANCE STYLE<select value={performanceStyle} onChange={e=>setPerformanceStyle(e.target.value)}><option value="conversational">Conversational</option><option value="confident">Confident</option><option value="restrained">Restrained</option><option value="emphatic">Emphatic</option><option value="storytelling">Storytelling</option></select></label>
                    <button className="outline-button" type="button" onClick={directCharacterPerformance} disabled={performanceDirectionLoading||!activeProjectId||!facialVoiceAssetId}>{performanceDirectionLoading?"Directing character performance...":"Run Character Performance Director"} <ArrowUpRight size={14}/></button>
                    {performanceDirectionError&&<div className="engine-error">{performanceDirectionError}</div>}
                    {performanceDirection&&<div className="supervisor-report">
                      <div className="supervisor-summary"><div><span>DIRECTOR BEATS</span><b>{performanceDirection.director_beats?.length||0}</b></div><div><span>KEYFRAMES</span><b>{performanceDirection.keyframe_count}</b></div><div><span>VOICED PITCH SAMPLES</span><b>{performanceDirection.vocal_features?.voiced_pitch_samples||0}</b></div></div>
                      <p>Acoustic delivery: {performanceDirection.vocal_features?.median_pitch_hz?Math.round(performanceDirection.vocal_features.median_pitch_hz)+" Hz median pitch":"pitch unavailable"} · {performanceDirection.duration_seconds?.toFixed(2)}s</p>
                      <div className="animation-export-links"><a className="text-button" href={apiBase+performanceDirection.report_url} target="_blank" rel="noreferrer">Download director report JSON</a><a className="text-button" href={performanceDirection.blender_script_url} target="_blank" rel="noreferrer">Get performance Blender importer</a></div>
                      <p className="story-note">{(performanceDirection.limitations||[]).join(" ")}</p>
                    </div>}
                  </div>
                  <div className="supervisor-report">
                    <div className="section-kicker">ACTION & BLOCKING ENGINE</div>
                    <p>Generate a procedural movement track for the active Hifield character.</p>
                    <div className="form-grid">
                      <label>ACTION<select value={blockingAction} onChange={e=>setBlockingAction(e.target.value)}><option value="idle">Idle</option><option value="walk">Walk forward</option><option value="run">Run</option><option value="stop">Stop</option><option value="turn">Turn</option><option value="sit">Sit</option><option value="stand">Stand</option><option value="reach">Reach</option><option value="point">Point</option><option value="wave">Wave</option></select></label>
                      <label>DURATION (SECONDS)<input type="number" min="0.25" max="30" step="0.25" value={blockingDuration} onChange={e=>setBlockingDuration(Number(e.target.value))}/></label>
                    </div>
                    <button className="outline-button" type="button" onClick={generateActionBlocking} disabled={blockingLoading||!activeProjectId}>{blockingLoading?"Building action track...":"Generate action & blocking track"} <ArrowUpRight size={14}/></button>
                    {blockingError&&<div className="engine-error">{blockingError}</div>}
                    {blockingResult&&<><div className="supervisor-summary"><div><span>KEYFRAMES</span><b>{blockingResult.keyframe_count}</b></div><div><span>DURATION</span><b>{blockingResult.duration_seconds}s</b></div><div><span>FPS</span><b>{blockingResult.fps}</b></div></div><div className="animation-export-links"><a className="text-button" href={apiBase+blockingResult.report_url} target="_blank" rel="noreferrer">Download action JSON</a><a className="text-button" href={blockingResult.blender_script_url} target="_blank" rel="noreferrer">Get Blender importer</a></div><p className="story-note">{(blockingResult.limitations||[]).join(" ")}</p></>}
                  </div>
                  <div className="supervisor-report">
                    <div className="section-kicker">MULTI-CHARACTER CHOREOGRAPHY</div>
                    <p>Stage two actors, coordinate their movement, and time a dialogue exchange.</p>
                    <div className="form-grid">
                      <label>ACTOR ONE<input value={choreoActorA} onChange={e=>setChoreoActorA(e.target.value)}/></label>
                      <label>ACTOR ONE ACTION<select value={choreoActionA} onChange={e=>setChoreoActionA(e.target.value)}><option value="idle">Idle</option><option value="walk">Walk</option><option value="turn">Turn</option><option value="reach">Reach</option><option value="point">Point</option><option value="wave">Wave</option></select></label>
                      <label>ACTOR TWO<input value={choreoActorB} onChange={e=>setChoreoActorB(e.target.value)}/></label>
                      <label>ACTOR TWO ACTION<select value={choreoActionB} onChange={e=>setChoreoActionB(e.target.value)}><option value="idle">Idle</option><option value="walk">Walk</option><option value="turn">Turn</option><option value="reach">Reach</option><option value="point">Point</option><option value="wave">Wave</option></select></label>
                      <label>DIALOGUE SPEAKER<select value={choreoSpeaker} onChange={e=>setChoreoSpeaker(e.target.value)}><option value={choreoActorA}>{choreoActorA}</option><option value={choreoActorB}>{choreoActorB}</option></select></label>
                      <label>CAMERA SHOT<select value={choreoShot} onChange={e=>setChoreoShot(e.target.value)}><option value="two_shot">Two shot</option><option value="wide">Wide</option><option value="medium">Medium</option><option value="close_up">Close-up</option><option value="over_shoulder">Over shoulder</option></select></label>
                    </div>
                    <label>DIALOGUE LINE<input value={choreoDialogue} onChange={e=>setChoreoDialogue(e.target.value)}/></label>
                    <button className="outline-button" type="button" onClick={generateChoreography} disabled={choreoLoading||!activeProjectId}>{choreoLoading?"Choreographing actors...":"Generate multi-character choreography"} <ArrowUpRight size={14}/></button>
                    {choreoError&&<div className="engine-error">{choreoError}</div>}
                    {choreoResult&&<><div className="supervisor-summary"><div><span>ACTORS</span><b>{choreoResult.actors?.length||0}</b></div><div><span>DIALOGUE CUES</span><b>{choreoResult.dialogue_cues?.length||0}</b></div><div><span>DURATION</span><b>{choreoResult.duration_seconds}s</b></div></div>
                    <div className="stage-preview-card">
                      <div className="stage-preview-head"><div><span className="section-kicker">DIRECTOR'S STAGE · TOP VIEW</span><h4>Blocking preview</h4></div><span className="stage-live-pill">SCENE MAP</span></div>
                      <svg className="stage-preview-svg" viewBox="0 0 720 300" role="img" aria-label="Top-down scene blocking preview showing actor positions and camera framing">
                        <defs><pattern id="stageGrid" width="36" height="36" patternUnits="userSpaceOnUse"><path d="M 36 0 L 0 0 0 36" fill="none" stroke="#283646" strokeWidth="1"/></pattern></defs>
                        <rect x="18" y="16" width="684" height="268" rx="12" fill="#0b131d" stroke="#344354"/><rect x="19" y="17" width="682" height="266" rx="11" fill="url(#stageGrid)"/>
                        <path d="M360 28 V272 M30 150 H690" stroke="#607285" strokeDasharray="4 6" opacity=".35"/>
                        <rect x="115" y="54" width="490" height="192" rx="8" fill="none" stroke="#ff9a7b" strokeDasharray="8 5" opacity=".7"/>
                        <text x="128" y="44" fill="#ffb39b" fontSize="10">CAMERA SAFE FRAME · {choreoResult.camera_staging?.shot_type?.replaceAll("_"," ").toUpperCase()}</text>
                        {(choreoResult.actors||[]).map((actor,index)=>{const frames=actor.keyframes||[];let frame=frames[0]||{};for(let j=0;j<frames.length;j++){if(Number(frames[j].time_seconds||0)<=choreoPreviewTime)frame=frames[j];else break;}const pos=frame.stage_position||actor.initial_stage_position||{x:index?1.1:-1.1,z:0};const cx=Math.max(48,Math.min(672,360+Number(pos.x||0)*64));const cy=Math.max(42,Math.min(258,150+Number(pos.z||0)*48));const speaking=frame.dialogue_state==="speaking";return <g key={actor.character_name}><circle cx={cx} cy={cy} r="19" fill={index===0?"#ff795c":"#8b7cf6"} opacity=".2"/><circle cx={cx} cy={cy} r="10" fill={index===0?"#ff9a7b":"#a99bff"} stroke="#f3f5f8" strokeWidth="1.5"/><path d={`M ${cx} ${cy-15} l -5 -8 h 10 z`} fill={index===0?"#ffb39b":"#c7bdff"}/><text x={cx} y={cy+34} textAnchor="middle" fill="#eef2f7" fontSize="12" fontWeight="600">{actor.character_name}</text>{speaking&&<text x={cx} y={cy-28} textAnchor="middle" fill="#ffb39b" fontSize="10">SPEAKING</text>}</g>})}
                        <path d="M360 270 l-9 12 h18 z" fill="#d9e2ee"/><text x="360" y="264" textAnchor="middle" fill="#aab8c8" fontSize="9">CAMERA</text>
                      </svg>
                      <div className="stage-preview-controls"><label>PREVIEW TIME <strong>{Number(choreoPreviewTime).toFixed(1)}s</strong></label><input type="range" min="0" max={Math.max(0.1,Number(choreoResult.duration_seconds)||5)} step="0.1" value={Math.min(choreoPreviewTime,Number(choreoResult.duration_seconds)||5)} onChange={e=>setChoreoPreviewTime(Number(e.target.value))}/><button className="text-button" type="button" onClick={()=>setChoreoPreviewTime(0)}>Reset</button></div>
                      <p className="story-note">Top-down blocking preview from generated stage coordinates and keyframes. This is a 2D planning visual, not a live 3D viewport or rendered animation.</p>
                    </div>
                    <p>{choreoResult.camera_staging?.shot_type} · {choreoResult.camera_staging?.focal_length_mm}mm · stage span {choreoResult.camera_staging?.horizontal_stage_span_metres}m</p><div className="animation-export-links"><a className="text-button" href={apiBase+choreoResult.report_url} target="_blank" rel="noreferrer">Download choreography JSON</a><a className="text-button" href={choreoResult.blender_script_url} target="_blank" rel="noreferrer">Get Blender importer</a></div><p className="story-note">{(choreoResult.limitations||[]).join(" ")}</p></>}
                  </div>
                  {audioAlignedAnimation&&<div className="supervisor-report">
                    <div className="supervisor-summary"><div><span>ALIGNED WORDS</span><b>{audioAlignedAnimation.aligned_words?.length||0}</b></div><div><span>KEYFRAMES</span><b>{audioAlignedAnimation.keyframe_count}</b></div><div><span>FPS</span><b>{audioAlignedAnimation.fps}</b></div></div>
                    <p>Audio-derived word boundaries · {audioAlignedAnimation.language||"language not reported"} · {audioAlignedAnimation.duration_seconds?.toFixed(2)}s</p>
                    <div className="animation-export-links"><a className="text-button" href={apiBase+audioAlignedAnimation.animation_url} target="_blank" rel="noreferrer">Download audio-aligned animation JSON</a><a className="text-button" href={audioAlignedAnimation.blender_script_url} target="_blank" rel="noreferrer">Get Blender importer</a></div>
                    <p className="story-note">{(audioAlignedAnimation.limitations||[]).join(" ")}</p>
                  </div>}
                  <button className="outline-button" type="button" onClick={generateFacialAnimation} disabled={facialLoading||!activeProjectId}>{facialLoading?"Building facial keyframes...":"Generate facial animation"} <ArrowUpRight size={14}/></button>
                  {facialError&&<div className="engine-error">{facialError}</div>}
                  {facialAnimation&&<div className="supervisor-report">
                    <div className="supervisor-summary"><div><span>KEYFRAMES</span><b>{facialAnimation.keyframe_count}</b></div><div><span>FPS</span><b>{facialAnimation.fps}</b></div><div><span>VISEMES</span><b>{facialAnimation.viseme_events?.length||0}</b></div></div>
                    <p>{facialAnimation.character_name} · {facialAnimation.emotion} · {facialAnimation.delivery} · estimated text timing.</p>
                    <div className="animation-export-links"><a className="text-button" href={apiBase+facialAnimation.animation_url} target="_blank" rel="noreferrer">Download facial animation JSON</a><a className="text-button" href={facialAnimation.blender_script_url} target="_blank" rel="noreferrer">Get Blender facial animation importer</a></div>
                    <p className="story-note">In Blender, open your reconstructed .blend file, then run the importer with this animation JSON. Audio is not automatically analyzed or aligned.</p>
                    <p className="story-note">{(facialAnimation.limitations||[]).join(" ")}</p>
                  </div>}
                </div>
                <div className="supervisor-actions performance-engine-panel">
                  <div className="eyebrow">CHARACTER PERFORMANCE ENGINE</div>
                  <h3>Analyze pose, gestures & visible expression</h3>
                  <p className="story-note">Samples body keypoints, joint angles, gesture cues and screen-space movement. Facial annotations describe visible features only.</p>
                  <label>PERFORMANCE SAMPLING<select value={performanceFps} onChange={e=>setPerformanceFps(Number(e.target.value))}><option value={1}>1 sample / second</option><option value={2}>2 samples / second</option><option value={3}>3 samples / second</option><option value={5}>5 samples / second</option></select></label>
                  <button className="outline-button" type="button" onClick={runCharacterPerformance} disabled={performanceLoading||!continuityVideoUrl.trim()||!activeProjectId}><Activity size={15}/>{performanceLoading?"Analyzing performance...":"Analyze character performance"} <ArrowUpRight size={14}/></button>
                  {performanceError&&<div className="engine-error">{performanceError}</div>}
                  {performanceReport&&<div className="supervisor-report">
                    <div className="supervisor-summary"><div><span>FRAMES</span><b>{performanceReport.frames_analyzed}</b></div><div><span>PEOPLE DETECTED</span><b>{performanceReport.summary.total_person_detections}</b></div><div><span>GESTURE CUES</span><b>{performanceReport.summary.visible_gesture_labels.length}</b></div></div>
                    <p>Pose model: {performanceReport.pose_model} · {performanceReport.sampling_fps} samples/sec · {performanceReport.duration_seconds}s</p><p><b>Shot continuity direction:</b> {performanceReport.shot_continuity_guidance}</p>
                    {(performanceReport.frames||[]).map((frame,index)=><article className="supervisor-frame" key={index}><div><b>{frame.time_seconds.toFixed(2)}s · {frame.people_detected} subject(s)</b>
                      {frame.people.map(person=><div key={person.person_index}><span>Subject {person.person_index+1} · {person.gestures.length?person.gestures.join(", "):"No heuristic gesture detected"}</span><small>Joint angles: {Object.entries(person.joint_angles_degrees).filter(([,v])=>v!==null).map(([k,v])=>k+" "+v+"°").join(" · ")||"Insufficient keypoints"}</small><small>Torso lean: {person.torso_lean_degrees===null?"Unknown":person.torso_lean_degrees+"°"} · Screen displacement: {person.screen_displacement_since_previous?person.screen_displacement_since_previous.join(", "):"First observation"}</small></div>)}
                      {frame.visible_facial_cues&&<small>Visible face cues: {frame.visible_facial_cues.status==="analyzed"?(frame.visible_facial_cues.visible_cues||[]).join(", ")||"No clear cues":frame.visible_facial_cues.note||"Not analyzed"}</small>}
                    </div></article>)}
                    <div className="retargeting-controls">
                      <label>SUBJECT TO RETARGET<select value={retargetSubject} onChange={e=>setRetargetSubject(Number(e.target.value))}>{[...new Set((performanceReport.frames||[]).flatMap(f=>(f.people||[]).map(p=>p.person_index)))].sort((a,b)=>a-b).map(index=><option key={index} value={index}>Detected subject {index+1}</option>)}</select></label>
                      <label>KEYFRAME SMOOTHING<select value={retargetSmoothing} onChange={e=>setRetargetSmoothing(Number(e.target.value))}><option value={1}>Off — preserve original motion</option><option value={3}>Light — 3-frame average</option><option value={5}>Strong — 5-frame average</option></select></label>
                      <button className="outline-button" type="button" onClick={runMotionRetargeting} disabled={retargetLoading||!performanceReport.performance_id}>{retargetLoading?"Retargeting motion...":"Create reusable 2D animation"} <ArrowUpRight size={14}/></button>
                      {retargetError&&<div className="engine-error">{retargetError}</div>}
                      {retargetResult&&<div className="supervisor-report"><div className="supervisor-summary"><div><span>KEYFRAMES</span><b>{retargetResult.keyframe_count}</b></div><div><span>SKIPPED</span><b>{retargetResult.source_frames_skipped}</b></div><div><span>FORMAT</span><b>2D SKELETON</b></div></div><p>Animation data is ready for binding to a compatible 2D puppet rig. It preserves sampled joint directions and applies target proportion scales.</p>
                        <div className="hifield-animation-preview">
                          <div className="animation-preview-heading"><b>2D SKELETON PREVIEW</b><span>Frame {retargetPreviewIndex+1} / {retargetResult.frames.length}</span></div>
                          <svg viewBox="0 0 1000 1000" role="img" aria-label="Retargeted 2D skeleton preview">
                            {[[ "left_hip","right_hip"],["left_hip","left_shoulder"],["right_hip","right_shoulder"],["left_shoulder","right_shoulder"],["left_shoulder","left_elbow"],["left_elbow","left_wrist"],["right_shoulder","right_elbow"],["right_elbow","right_wrist"],["left_hip","left_knee"],["left_knee","left_ankle"],["right_hip","right_knee"],["right_knee","right_ankle"],["left_shoulder","nose"],["right_shoulder","nose"],["nose","left_eye"],["nose","right_eye"],["left_eye","left_ear"],["right_eye","right_ear"]].map((edge,index)=>{const f=retargetResult.frames[retargetPreviewIndex];const a=f&&f.joints[edge[0]],b=f&&f.joints[edge[1]];return a&&b?<line key={index} x1={a.x*1000} y1={a.y*1000} x2={b.x*1000} y2={b.y*1000} stroke="#e78b70" strokeWidth="18" strokeLinecap="round"/>:null;})}
                            {Object.entries(retargetResult.frames[retargetPreviewIndex]?.joints||{}).map(([name,point])=>point?<circle key={name} cx={point.x*1000} cy={point.y*1000} r={name.includes("eye")||name==="nose"?15:22} fill="#f2c5a8" stroke="#171b24" strokeWidth="7"/>:null)}
                          </svg>
                          <input aria-label="Preview animation frame" type="range" min="0" max={Math.max(0,retargetResult.frames.length-1)} value={retargetPreviewIndex} onChange={e=>setRetargetPreviewIndex(Number(e.target.value))}/>
                          <div className="animation-preview-footer"><span>{Number(retargetResult.frames[retargetPreviewIndex]?.time_seconds||0).toFixed(2)} seconds</span><span>Sampled keyframe preview</span></div>
                        </div>
                        <div className="animation-export-links"><a className="text-button" href={apiBase+retargetResult.animation_url} target="_blank" rel="noreferrer">Open retargeted animation JSON</a><a className="text-button" href="https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_import.py" target="_blank" rel="noreferrer">Get Blender import script</a></div><p className="story-note">{(retargetResult.limitations||[]).join(" ")}</p></div>}
                    </div>
                    <a className="text-button" href={apiBase+performanceReport.report_url} target="_blank" rel="noreferrer">Open performance JSON report</a>
                    <p className="story-note">{(performanceReport.limitations||[]).join(" ")}</p>
                  </div>}
                  <p className="story-note">Uses optional Ultralytics pose weights configured by <code>HIFIELD_POSE_MODEL</code>. Facial cues need a configured vision provider.</p>
                </div>
                <p className="story-note">Install optional backend dependencies: <code>pip install -r engine/requirements-tracking.txt</code>. First use may download YOLO model weights.</p>
              </div>
              {temporalAnalysis&&<div className="supervisor-report temporal-report">
                <div className="supervisor-summary">
                  <div><span>TEMPORAL STATUS</span><b>{(temporalAnalysis.overall_status||"screened").replaceAll("_"," ").toUpperCase()}</b></div>
                  <div><span>FRAMES ANALYZED</span><b>{temporalAnalysis.frames_analyzed}</b></div>
                  <div><span>IDENTITIES</span><b>{temporalAnalysis.profiles_analyzed}</b></div>
                </div>
                <p>Ordered samples: {(temporalAnalysis.sample_timestamps_seconds||[]).map(t=>Number(t).toFixed(1)+"s").join(" · ")}</p>
                {(temporalAnalysis.results||[]).map(item=><article className="supervisor-frame" key={item.profile_id}>
                  <div><b>{item.entity_name}</b><span>{(item.status||"screened").replaceAll("_"," ").toUpperCase()} · {item.confidence==null?"No confidence":item.confidence+"% confidence"}</span>
                  <small>Identity: {item.identity_continuity===true?"Consistent":item.identity_continuity===false?"Possible drift":"Uncertain"}</small>
                  <small>Motion: {item.motion_continuity===true?"Consistent":item.motion_continuity===false?"Review trajectory":"Uncertain"}</small>
                  {(item.potential_discontinuities||[]).map((issue,index)=><small key={index}>Potential issue: {typeof issue==="string"?issue:JSON.stringify(issue)}</small>)}
                  {(item.camera_explanations||[]).map((issue,index)=><small key={"camera"+index}>Camera/edit explanation: {typeof issue==="string"?issue:JSON.stringify(issue)}</small>)}
                  {item.error&&<small>{item.error}</small>}
                  <small>{item.rationale}</small></div>
                </article>)}
                <p className="story-note">{(temporalAnalysis.limitations||[]).join(" ")}</p>
              </div>}
              {continuityScanResult&&<div className="supervisor-report">
                <div className="supervisor-summary"><div><span>SCAN RESULT</span><b>{continuityScanResult.overall_status.replaceAll("_"," ").toUpperCase()}</b></div><div><span>FRAMES SAMPLED</span><b>{continuityScanResult.frames_sampled}</b></div><div><span>FLAGS</span><b>{continuityScanResult.flagged_comparisons}</b></div></div>
                <p>{continuityScanResult.summary}</p>
                <div className="supervisor-frames">{continuityScanResult.frames.map(frame=><article className={"supervisor-frame "+(frame.status==="review"?"needs-review":"")} key={frame.frame_index}><img src={apiBase+frame.frame_url} alt={"Extracted frame at "+frame.timestamp_label}/><div><b>{frame.timestamp_label}</b><span>{frame.status==="review"?"REVIEW REQUIRED":"SCREENED"}</span>{frame.comparisons.map((item,i)=><small key={i}>{item.entity_name}: {item.similarity_score==null?"Not compared":item.similarity_score+"%"}</small>)}{(frame.flagged_entities||[]).map(item=><button className="text-button repair-trigger" type="button" key={item.profile_id} onClick={()=>prepareShotRepair(frame,item)}>Repair {item.entity_name}</button>)}</div></article>)}</div>
                <p className="story-note">These are screening flags, not confirmed identity mismatches. Review the actual frame and surrounding footage before taking action.</p>
                {repairTarget&&<form className="shot-repair-form" onSubmit={submitShotRepair}>
                  <div className="story-form-heading"><span>SHOT REPAIR WORKBENCH</span><span className="draft-pill">HUMAN REVIEW</span></div>
                  <div className="repair-target-preview"><img src={apiBase+repairTarget.frame.frame_url} alt="Selected flagged frame"/><div><b>{repairTarget.comparison.entity_name} · {repairTarget.frame.timestamp_label}</b><small>Flagged similarity: {repairTarget.comparison.similarity_score}%</small></div></div>
                  <label>CANONICAL IDENTITY PROFILE<select value={repairProfileId} onChange={e=>setRepairProfileId(e.target.value)}>{visualProfiles.filter(p=>p.status==="active").map(profile=><option key={profile.profile_id} value={profile.profile_id}>{profile.entity_type} · {profile.name}</option>)}</select></label>
                  <label>REPLACEMENT SHOT DIRECTION<textarea rows={6} value={repairPrompt} onChange={e=>setRepairPrompt(e.target.value)}/></label>
                  <label>CLIP LENGTH<select value={repairDuration} onChange={e=>setRepairDuration(Number(e.target.value))}><option value={3}>3 seconds</option><option value={5}>5 seconds</option><option value={8}>8 seconds</option><option value={10}>10 seconds</option><option value={15}>15 seconds</option></select></label>
                  <button className="primary-button story-submit" type="submit" disabled={repairLoading||!repairProfileId}><Sparkles size={15}/>{repairLoading?"Submitting replacement...":"Generate replacement shot"}<ArrowUpRight size={15}/></button>
                  {repairError&&<div className="engine-error">{repairError}</div>}
                  <p className="story-note">The sampled frame identifies the repair target and timestamp. The provider receives the written repair prompt and canonical identity notes; local frame pixels are not sent as a reference image.</p>
                </form>}
                {videoJobs.filter(job=>job.repair_context?.project_id===activeProjectId).length>0&&<div className="repair-job-list"><div className="eyebrow">REPLACEMENT SHOTS</div>{videoJobs.filter(job=>job.repair_context?.project_id===activeProjectId).map(job=><article className="video-job-card" key={job.job_id}><div className="video-job-head"><span className={"job-state "+(job.status||"starting")}>{job.status||"starting"}</span><small>{job.repair_context.profile_name} · {Number(job.repair_context.timestamp_seconds).toFixed(1)}s target</small></div><p>{job.prompt}</p>{job.video_url&&<video className="generated-video" controls preload="metadata" src={job.video_url}/>}{job.error&&<div className="engine-error">{job.error}</div>}{job.repair_evaluation_loading&&<div className="engine-status"><i/> AUTOMATIC CONTINUITY COMPARISON RUNNING</div>}{job.repair_evaluation&&<div className="visual-method"><span>REPLACEMENT CONTINUITY REPORT</span><p>Character reference similarity: {job.repair_evaluation.average_identity_similarity ?? "Unavailable"}% · {job.repair_evaluation.flagged_identity_checks} flagged identity checks · {job.repair_evaluation.flagged_neighbor_boundaries||0} flagged boundaries · {job.repair_evaluation.status.replaceAll("_"," ")}</p>{(job.repair_evaluation.neighbor_boundary_checks||[]).map((check,i)=><p key={i}>{check.boundary} neighbor match: {check.similarity_score ?? "Unavailable"}%</p>)}<small>Automated screening only. Review the clip manually before approval.</small></div>}{job.repair_evaluation_error&&<><div className="engine-error">Comparison could not complete: {job.repair_evaluation_error}</div><button className="outline-button" type="button" onClick={()=>refreshVideoJob(job.job_id)}>Retry continuity comparison</button></>}{job.status==="succeeded"&&<button className="primary-button" type="button" disabled={job.repair_approved||!job.repair_evaluation} onClick={()=>approveRepairToTimeline(job)}>{job.repair_approved?"Approved · in Film Editor":job.repair_evaluation?"Approve replacement & add to timeline":"Waiting for continuity comparison"}</button>}</article>)}</div>}
              </div>}
              {continuityScanHistory.length>0&&<div className="visual-method"><span>PROJECT SCAN HISTORY</span>{continuityScanHistory.slice(0,10).map(scan=><p key={scan.scan_id}>{new Date(scan.created_at*1000).toLocaleString()} · {scan.flagged_comparisons} flags · {scan.overall_status.replaceAll("_"," ")}</p>)}</div>}
            </div>
          </section> : active === "3D Character Lab" ? <CharacterReconstructionStudio apiBase={apiBase} onStageAsset={publishStageAsset} /> : active === "3D Stage" ? <section className="stage3d-workspace">
            <div className="story-intro"><div><div className="eyebrow">06 / VIRTUAL PRODUCTION</div><h2>Direct the scene in 3D.</h2><p>Preview choreography on a navigable virtual stage. Use the generated actor tracks as the starting point for blocking, framing and performance review.</p></div><div className="story-orb"><Box size={32}/></div></div>
            <div className="stage3d-toolbar"><div><span className="editor-live-dot"/><b>{choreoResult ? "Choreography connected" : "Preview environment"}</b><small>{choreoResult ? (choreoResult.actors||[]).length+" actors · "+(choreoResult.duration_seconds||0)+" sec" : "Sample actors · load a rigged character from Character Lab"}</small></div><button className="outline-button" type="button" onClick={()=>setActive("Scene planner")}>Open scene planner <ArrowUpRight size={13}/></button></div>
            <Stage3D choreography={choreoResult} characterAssets={stageCharacters} facialAnimation={stageActingTrack||audioAlignedAnimation} interactionReport={interactionReport} cameraPath={cameraPath} onSaveCameraPath={saveManualCameraPath} />
            <div className="supervisor-report interaction-workbench">
              <div className="section-kicker">PROFESSIONAL CHARACTER INTERACTION & MOTION</div>
              <p>Resolve actor spacing, prop/point hand contacts and planted-foot constraints from the current choreography. Source choreography remains unchanged.</p>
              <div className="form-grid">
                <label>MINIMUM ACTOR SEPARATION (METRES)<input type="number" min="0.4" max="3" step="0.05" value={interactionSeparation} onChange={e=>setInteractionSeparation(Number(e.target.value))}/></label>
                <label>INTERACTION PRESET<button className="text-button" type="button" onClick={()=>{setInteractionPropsJson(JSON.stringify([{id:"briefcase",name:"Briefcase",position:[0.35,0.95,0.25],radius:0.18}],null,2));setInteractionEventsJson(JSON.stringify([{type:"hand_contact",actor:choreoActorA,hand:"right",start_seconds:0.5,end_seconds:2.5,prop_id:"briefcase"},{type:"foot_lock",actor:choreoActorB,foot:"left",start_seconds:0,end_seconds:1.5}],null,2));}}>Load sample prop handoff</button></label>
              </div>
              <label>PROPS JSON<textarea rows={4} value={interactionPropsJson} onChange={e=>setInteractionPropsJson(e.target.value)} placeholder={'[{"id":"briefcase","name":"Briefcase","position":[0.35,0.95,0.25],"radius":0.18}]'}/></label>
              <label>INTERACTION EVENTS JSON<textarea rows={5} value={interactionEventsJson} onChange={e=>setInteractionEventsJson(e.target.value)} placeholder={'[{"type":"hand_contact","actor":"Character A","hand":"right","start_seconds":0.5,"end_seconds":2.5,"prop_id":"briefcase"},{"type":"foot_lock","actor":"Character B","foot":"left","start_seconds":0,"end_seconds":1.5}]'}/></label>
              <button className="primary-button story-submit" type="button" onClick={solveCharacterInteractions} disabled={interactionLoading||!choreoResult}>{interactionLoading?"Solving actor interactions...":"Solve interactions & update 3D stage"} <ArrowUpRight size={14}/></button>
              {interactionError&&<div className="engine-error">{interactionError}</div>}
              {interactionReport&&<><div className="supervisor-summary"><div><span>COLLISION CORRECTIONS</span><b>{interactionReport.diagnostics?.collision_corrections||0}</b></div><div><span>HAND REACH SAMPLES</span><b>{interactionReport.diagnostics?.hand_reach_solves||0}</b></div><div><span>WARNINGS</span><b>{interactionReport.diagnostics?.unresolved_warnings||0}</b></div></div><div className="animation-export-links"><a className="text-button" href={apiBase+interactionReport.report_url} target="_blank" rel="noreferrer">Download interaction solve JSON</a></div><p className="story-note">{(interactionReport.limitations||[]).join(" ")}</p></>}
              {!choreoResult&&<p className="story-note">Create choreography in the Production Control Center before solving interactions.</p>}
            </div>
            <div className="supervisor-report interaction-workbench camera-path-workbench">
              <div className="section-kicker">ADVANCED CAMERA PATH & CINEMATOGRAPHY ENGINE</div>
              <p>Create an animated virtual camera move synchronized to the scene timeline. Generated paths include three editable-ready position, look-target and lens keyframes.</p>
              <div className="form-grid">
                <label>CAMERA MOVEMENT<select value={cameraMovement} onChange={e=>setCameraMovement(e.target.value)}><option value="dolly_in">Dolly in</option><option value="dolly_out">Dolly out</option><option value="truck_left">Truck left</option><option value="truck_right">Truck right</option><option value="crane_up">Crane up</option><option value="crane_down">Crane down</option><option value="orbit">Orbit</option><option value="tracking">Tracking</option><option value="push_pull">Push / pull</option></select></label>
                <label>MOVE DURATION (SECONDS)<input type="number" min="0.5" max="600" step="0.5" value={cameraDuration} onChange={e=>setCameraDuration(Number(e.target.value))}/></label>
                <label>START LENS (FOV DEGREES)<input type="number" min="18" max="90" value={cameraStartFov} onChange={e=>setCameraStartFov(Number(e.target.value))}/></label>
                <label>END LENS (FOV DEGREES)<input type="number" min="18" max="90" value={cameraEndFov} onChange={e=>setCameraEndFov(Number(e.target.value))}/></label>
                <label>FOCUS DISTANCE (METRES)<input type="number" min="0.5" max="100" step="0.5" value={cameraFocusDistance} onChange={e=>setCameraFocusDistance(Number(e.target.value))}/></label>
                <label className="checkbox-line"><input type="checkbox" checked={cameraSafeFraming} onChange={e=>setCameraSafeFraming(e.target.checked)}/> AUTO SAFE FRAMING · actor bounds</label>
              </div>
              <button className="primary-button story-submit" type="button" onClick={generateCameraPath} disabled={cameraLoading||!choreoResult}>{cameraLoading?"Planning camera move...":"Generate camera path & preview"} <ArrowUpRight size={14}/></button>
              {cameraError&&<div className="engine-error">{cameraError}</div>}
              {cameraPath&&<><div className="supervisor-summary"><div><span>CAMERA MOVE</span><b>{cameraPath.movement?.replaceAll("_"," ")}</b></div><div><span>KEYFRAMES</span><b>{cameraPath.keyframes?.length||0}</b></div><div><span>FOCUS DISTANCE</span><b>{cameraPath.focus_distance_metres}m</b></div><div><span>FRAME WARNINGS</span><b>{cameraPath.safety_report?.summary?.warning_count??0}</b></div></div><div className="animation-export-links"><a className="text-button" href={apiBase+cameraPath.report_url} target="_blank" rel="noreferrer">Download camera path JSON</a><button className="text-button" type="button" onClick={()=>setCameraPath(null)}>Clear generated path</button></div><p className="story-note">{(cameraPath.safety_report?.warnings||[]).slice(0,5).map(w=>w.code.replaceAll("_"," ")+ " @ "+w.time_seconds+"s").join(" · ")}</p><p className="story-note">{(cameraPath.limitations||[]).join(" ")}</p></>}
              <p className="story-note">For a custom move, use Capture camera keyframe in the Stage controls at different timeline positions. Captured paths are preview-only until exported or saved.</p>
            </div>
            <div className="stage3d-notes"><div><b>What this stage does</b><p>Renders a real 3D preview with orbit controls, actor markers, stage grid, lighting and camera framing. When choreography is available, actor positions follow its keyframes as you scrub.</p></div><div><b>Next production upgrade</b><p>Multiple rigged actors can now share the stage; choose a director framing preset and preview their coordinated movement with synchronized playback controls.</p></div></div>
          </section> : active === "Scene planner" ? <section className="scene-workspace">
            <div className="story-intro"><div><div className="eyebrow">05 / SCENE INTELLIGENCE</div><h2>Turn the story into filmable scenes.</h2><p>Build a causal scene sequence with character movement, conflict, emotional turns and continuity — ready for shot design.</p></div><div className="story-orb"><Clapperboard size={32}/></div></div>
            <div className="scene-layout">
              <form className="story-form" onSubmit={generateSceneBreakdown}>
                <div className="story-form-heading"><span>SCENE BLUEPRINT</span><span className="draft-pill">ENGINE WORKFLOW</span></div>
                <div className="engine-status"><i/> STORY {engineResult ? "PACKAGE CONNECTED" : storyPremise.trim() ? "PREMISE AVAILABLE" : "INPUT REQUIRED"}</div>
                <label>SCENE COUNT TARGET<select value={sceneCount} onChange={e=>setSceneCount(e.target.value)}><option>6–8 scenes</option><option>12–16 scenes</option><option>20–30 scenes</option><option>Full feature sequence</option><option>One sequence only</option></select></label>
                <label>SCENE FOCUS / SEQUENCE <textarea rows={4} value={sceneFocus} onChange={e=>setSceneFocus(e.target.value)} placeholder="Optional: focus on the opening, a turning point, a chase, a confrontation, or the full story..."/></label>
                <label>PRODUCTION CONSTRAINTS <textarea rows={3} value={sceneConstraints} onChange={e=>setSceneConstraints(e.target.value)} placeholder="Optional: limited locations, small cast, practical effects, budget or runtime constraints..."/></label>
                <button className="primary-button story-submit" type="submit" disabled={sceneLoading}><Sparkles size={16}/>{sceneLoading ? "Breaking down scenes..." : "Generate scene breakdown"} <ArrowUpRight size={15}/></button>
                <div className={"engine-status " + engineHealth}><i/>{engineHealth === "ready" ? "ENGINE CONNECTED" : engineHealth === "needs-key" ? "ENGINE ONLINE · PROVIDER KEY REQUIRED" : engineHealth === "offline" ? "ENGINE OFFLINE · START API SERVER" : "CHECKING ENGINE"}</div>
                {sceneError && <div className="engine-error">{sceneError}</div>}
                <p className="story-note">Uses the approved story package, saved characters and world bibles as context. Output is a written production breakdown; it does not generate footage.</p>
              </form>
              <div className="scene-results">
                <div className="story-preview-top"><div><div className="eyebrow">SCENE ARCHIVE</div><h3>Production-ready breakdowns</h3></div><span className="preview-number">{String(scenes.length).padStart(2,"0")}</span></div>
                {scenes.length ? scenes.map(record=><article className="scene-archive-card" key={record.id}><div className="world-card-head"><div><h4>{record.name}</h4><span>{(record.content.scenes || []).length} SCENES · BREAKDOWN</span></div><button className="text-button" type="button" onClick={()=>setSceneResult(record.content)}>Open</button></div><p>{record.content.story_summary || "A saved scene sequence ready for review."}</p><button className="text-button world-remove" type="button" onClick={()=>setScenes(prev=>prev.filter(x=>x.id!==record.id))}>Remove from archive</button></article>) : <div className="story-placeholder"><div className="placeholder-mark"><Clapperboard size={24}/></div><p>Your generated scenes will appear here with sluglines, story purpose, action, conflict and continuity notes.</p><span>NO SCENE BREAKDOWNS YET</span></div>}
                {sceneResult && <div className="engine-output"><div className="engine-output-head"><div><div className="eyebrow">LATEST ENGINE RESPONSE</div><h3>Scene breakdown · {(sceneResult.scenes || []).length} scenes</h3></div><button className="outline-button" type="button" onClick={()=>{navigator.clipboard?.writeText(JSON.stringify(sceneResult,null,2));setToast("Scene breakdown copied.");}}>Copy JSON</button></div><div className="scene-list">{(sceneResult.scenes || []).map((scene,index)=><article className="scene-card" key={scene.scene_number || index}><div className="scene-card-top"><span>SCENE {String(scene.scene_number || index+1).padStart(2,"0")}</span><b>{scene.slugline || scene.location || "UNTITLED SCENE"}</b></div><p>{scene.action_summary || scene.story_beat}</p><div className="scene-detail-grid"><div><small>PURPOSE</small><span>{scene.purpose || "—"}</span></div><div><small>CONFLICT</small><span>{scene.conflict || "—"}</span></div><div><small>EMOTIONAL TURN</small><span>{scene.emotional_turn || "—"}</span></div><div><small>CHARACTERS</small><span>{(scene.characters || []).join(", ") || "—"}</span></div></div><details><summary>Continuity & production notes</summary><pre>{JSON.stringify({entry_state:scene.entry_state,exit_state:scene.exit_state,props:scene.props,continuity_notes:scene.continuity_notes},null,2)}</pre></details></article>)}</div><button className="outline-button" type="button" onClick={()=>{const blob=new Blob([JSON.stringify(sceneResult,null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="hifield-scene-breakdown.json";a.click();URL.revokeObjectURL(url);}}>Export scene JSON</button></div>}
              </div>
            </div>
          </section> : active === "Shot & storyboard" ? <section className="shot-workspace">
            <div className="story-intro"><div><div className="eyebrow">06 / DIRECTOR'S WORKBENCH</div><h2>Design every frame before production.</h2><p>Turn approved scenes into a directed shot list, then prepare consistent storyboard prompts for each camera setup.</p></div><div className="story-orb"><Clapperboard size={32}/></div></div>
            <div className="pipeline-steps"><div className="pipeline-step complete"><span>01</span><b>Story & world</b><small>Creative foundations</small></div><div className="pipeline-step complete"><span>02</span><b>Scene breakdown</b><small>{sceneResult?.scenes?.length||scenes[0]?.content?.scenes?.length||0} scenes</small></div><div className="pipeline-step active"><span>03</span><b>Shot design</b><small>Camera & lighting</small></div><div className="pipeline-step"><span>04</span><b>Storyboard</b><small>Frame prompts</small></div></div>
            <div className="shot-layout"><form className="story-form" onSubmit={generateShotPlan}>
              <div className="story-form-heading"><span>DIRECTOR'S SHOT PLAN</span><span className="draft-pill">SHOT DESIGN</span></div>
              <div className="engine-status"><i/>{sceneResult?.scenes?.length||scenes[0]?.content?.scenes?.length?"SCENE BREAKDOWN CONNECTED":"SCENE BREAKDOWN REQUIRED"}</div>
              <label>VISUAL LANGUAGE<select value={shotStyle} onChange={e=>setShotStyle(e.target.value)}><option>Cinematic naturalism</option><option>Epic anamorphic cinema</option><option>Handheld documentary</option><option>Stylized animation</option><option>Noir high contrast</option><option>Dreamlike surrealism</option><option>Retro-futurist</option></select></label>
              <label>COVERAGE STRATEGY<select value={coverage} onChange={e=>setCoverage(e.target.value)}><option>Balanced coverage</option><option>Lean coverage · low budget</option><option>Highly detailed · premium</option><option>Dynamic action coverage</option><option>Intimate performance-led</option></select></label>
              <button className="primary-button story-submit" disabled={shotLoading} type="submit"><Sparkles size={16}/>{shotLoading?"Designing shots...":"Generate shot list"} <ArrowUpRight size={15}/></button>{shotError&&<div className="engine-error">{shotError}</div>}
              <div className="brief-divider"/><div className="story-form-heading"><span>STORYBOARD PROMPTS</span><span className="draft-pill">FRAME DESIGN</span></div><p className="story-note">Generate frame-by-frame prompts from the latest shot plan.</p>
              <button className="outline-button" type="button" disabled={storyboardLoading} onClick={generateStoryboard}>{storyboardLoading?"Writing prompts...":"Generate storyboard prompts"} <ArrowUpRight size={14}/></button>{storyboardError&&<div className="engine-error">{storyboardError}</div>}
              <div className={"engine-status "+engineHealth}><i/>{engineHealth==="ready"?"ENGINE CONNECTED":engineHealth==="needs-key"?"ENGINE ONLINE · PROVIDER KEY REQUIRED":engineHealth==="offline"?"ENGINE OFFLINE · START API SERVER":"CHECKING ENGINE"}</div>
              <p className="story-note">These workflows create production specifications and image prompts, not rendered images or footage.</p>
            </form>
            <div className="shot-results"><div className="story-preview-top"><div><div className="eyebrow">DIRECTOR'S PRODUCTION BOARD</div><h3>Shot list & storyboard</h3></div><span className="preview-number">{String(shotPlans.length).padStart(2,"0")}</span></div>
              {shotPlans.map(p=><article className="scene-archive-card" key={p.id}><div className="world-card-head"><div><h4>{p.name}</h4><span>{(p.content.shots||[]).length} SHOTS</span></div><button className="text-button" type="button" onClick={()=>setShotResult(p.content)}>Open</button></div></article>)}
              {shotResult&&<div className="engine-output"><div className="engine-output-head"><div><div className="eyebrow">SHOT DESIGN</div><h3>{(shotResult.shots||[]).length} camera setups</h3></div><button className="outline-button" type="button" onClick={()=>navigator.clipboard?.writeText(JSON.stringify(shotResult,null,2))}>Copy JSON</button></div><div className="shot-list">{(shotResult.shots||[]).map((v,i)=><article className="shot-card" key={v.shot_id||i}><div className="shot-card-head"><span>{v.shot_id||"SHOT "+(i+1)}</span><b>SCENE {v.scene_number||"—"} · {v.duration_seconds||"—"}s</b></div><h4>{v.shot_size||"Shot"} · {v.angle||"Camera angle"}</h4><p>{v.action_and_performance||"Performance direction pending."}</p><div className="shot-specs"><div><small>CAMERA</small><span>{v.camera_movement||"—"} · {v.lens_intent||"—"}</span></div><div><small>COMPOSITION</small><span>{v.composition||"—"}</span></div><div><small>LIGHTING</small><span>{v.lighting||"—"}</span></div><div><small>TRANSITION</small><span>{v.transition||"—"}</span></div></div><details><summary>Continuity constraints</summary><pre>{JSON.stringify(v.continuity_constraints||[],null,2)}</pre></details></article>)}</div></div>}
              {storyboardResult&&<div className="engine-output"><div className="engine-output-head"><div><div className="eyebrow">STORYBOARD FRAME PROMPTS</div><h3>{(storyboardResult.frames||[]).length} frames prepared</h3></div><button className="outline-button" type="button" onClick={()=>navigator.clipboard?.writeText(JSON.stringify(storyboardResult,null,2))}>Copy JSON</button></div><div className="frame-list">{(storyboardResult.frames||[]).map((v,i)=><article className="frame-card" key={v.frame_id||i}><div className="shot-card-head"><span>{v.frame_id||"FRAME "+(i+1)}</span><b>SCENE {v.scene_number||"—"} · {v.shot_id||"SHOT PENDING"}</b></div><p>{v.image_prompt||"Prompt pending."}</p><div className="shot-specs"><div><small>COMPOSITION</small><span>{v.composition||"—"}</span></div><div><small>CHARACTER LOCKS</small><span>{(v.character_reference_notes||[]).join(" · ")||"—"}</span></div></div><details><summary>Continuity & negative constraints</summary><pre>{JSON.stringify({continuity:v.continuity_lock,negative:v.negative_constraints},null,2)}</pre></details></article>)}</div></div>}
              {storyboardArchive.length>0&&<p className="story-note">{storyboardArchive.length} storyboard prompt set(s) saved in this browser.</p>}
              {!shotResult&&!storyboardResult&&<div className="story-placeholder"><div className="placeholder-mark"><Clapperboard size={24}/></div><p>Generate a scene breakdown, then create its shot list and storyboard prompts here.</p><span>DIRECTOR'S WORKBENCH READY</span></div>}
            </div></div>
          </section>
          : active === "Media lab" ? <section className="media-workspace">
            <div className="story-intro"><div><div className="eyebrow">07 / MEDIA GENERATION</div><h2>Turn production prompts into visual assets.</h2><p>Generate original still images for character references, locations, props and storyboard frames. Your API key stays on the engine server.</p></div><div className="story-orb"><ImagePlus size={32}/></div></div>
            <div className="media-layout">
              <form className="story-form" onSubmit={generateMediaImage}>
                <div className="story-form-heading"><span>IMAGE GENERATION</span><span className="draft-pill">LIVE PROVIDER</span></div>
                <label>IMAGE PROMPT<textarea required minLength={8} rows={8} value={mediaPrompt} onChange={e=>setMediaPrompt(e.target.value)} placeholder="A cinematic wide establishing frame of a remote mountain observatory at blue hour, weathered concrete, distant storm clouds, practical tungsten lights, anamorphic composition..."/></label>
                <label>ASPECT RATIO<select value={mediaSize} onChange={e=>setMediaSize(e.target.value)}><option value="1536x1024">Landscape · 3:2</option><option value="1024x1024">Square · 1:1</option><option value="1024x1536">Portrait · 2:3</option></select></label>
                <label>QUALITY<select value={mediaQuality} onChange={e=>setMediaQuality(e.target.value)}><option value="low">Draft · Low</option><option value="medium">Standard · Medium</option><option value="high">Premium · High</option></select></label>
                <button className="primary-button story-submit" type="submit" disabled={mediaLoading}><Sparkles size={16}/>{mediaLoading?"Rendering image...":"Generate image"}<ArrowUpRight size={15}/></button>
                <div className={"engine-status "+engineHealth}><i/>{engineHealth==="offline"?"ENGINE OFFLINE · START API":engineHealth==="unknown"?"CHECKING ENGINE":"IMAGE PROVIDER CONFIGURED · VERIFY CREDITS"}</div>
                {mediaError&&<div className="engine-error">{mediaError}</div>}
                <p className="story-note">Requires a provider account with image-generation access and billing enabled. Generated files are stored on the engine server in <code>engine/generated</code>; this development storage is local and not yet cloud-backed.</p>
              </form>
              <div className="media-gallery"><div className="story-preview-top"><div><div className="eyebrow">ASSET LIBRARY</div><h3>Generated visual assets</h3></div><span className="preview-number">{String(mediaAssets.length).padStart(2,"0")}</span></div>
                {mediaAssets.length ? <div className="media-grid">{mediaAssets.map(asset=><article className="media-card" key={asset.id}><a href={asset.url} target="_blank" rel="noreferrer"><img src={asset.url} alt={asset.prompt}/></a><div><span>{asset.size} · {asset.quality}</span><p>{asset.prompt}</p><button className="text-button" type="button" onClick={()=>{navigator.clipboard?.writeText(asset.url);setToast("Asset URL copied.")}}>Copy asset URL</button></div></article>)}</div> : <div className="story-placeholder"><div className="placeholder-mark"><ImagePlus size={24}/></div><p>Generated images will appear here. Start with a character reference, location concept or storyboard frame.</p><span>NO MEDIA ASSETS YET</span></div>}
              </div>
            </div>
          </section>

          : active === "Video lab" ? <section className="video-workspace">
            <div className="story-intro"><div><div className="eyebrow">08 / VIDEO GENERATION</div><h2>Bring approved frames into motion.</h2><p>Submit a text-to-video or image-guided generation job. Hifield tracks the provider job and stores completed clips in your local media library.</p></div><div className="story-orb"><Video size={32}/></div></div>
            <div className="media-layout">
              <form className="story-form" onSubmit={submitVideoGeneration}>
                <div className="story-form-heading"><span>VIDEO GENERATION</span><span className="draft-pill">ASYNC JOB</span></div>
                <label>DIRECTOR'S PROMPT<textarea required minLength={8} rows={8} value={videoPrompt} onChange={e=>setVideoPrompt(e.target.value)} placeholder="A slow cinematic dolly-in toward the protagonist standing in a rain-soaked observatory. Wind moves the coat, distant lightning reveals the mountain ridge, restrained natural performance, realistic physics..."/></label>
                <label>PUBLIC REFERENCE IMAGE URL <span className="optional">OPTIONAL</span><input value={videoImageUrl} onChange={e=>setVideoImageUrl(e.target.value)} placeholder="https://public-image-url..."/></label>
                <div className="video-options"><label>DURATION<select value={videoDuration} onChange={e=>setVideoDuration(Number(e.target.value))}><option value={5}>5 seconds</option><option value={8}>8 seconds</option><option value={10}>10 seconds</option><option value={15}>15 seconds</option></select></label><label>FRAME<select value={videoRatio} onChange={e=>setVideoRatio(e.target.value)}><option value="16:9">Landscape · 16:9</option><option value="9:16">Portrait · 9:16</option><option value="1:1">Square · 1:1</option></select></label></div>
                <label className="video-cost-consent"><input type="checkbox" checked={videoCostConsent} onChange={e=>setVideoCostConsent(e.target.checked)}/> I understand third-party video generation may be billable. Keep unchecked to prevent any billable request.</label>
                <button className="primary-button story-submit" type="submit" disabled={videoLoading||!videoCostConsent}><Sparkles size={16}/>{videoLoading?"Generating clip...":"Generate video"}<ArrowUpRight size={15}/></button>
                {videoError&&<div className="engine-error">{videoError}</div>}
                <p className="story-note">Video provider adapter: Alibaba HappyWan through Cloudflare AI Gateway. At the configured 720P setting, the published rate is about $0.14 per second (about $0.70 for 5 seconds or $2.10 for 15 seconds). Generation is locked to protect your $0 budget; no billable job runs until you approve usage and the account is enabled. Completed clips are saved in private project storage.</p>
              </form>
              <div className="media-gallery"><div className="story-preview-top"><div><div className="eyebrow">RENDER QUEUE</div><h3>Video generation jobs</h3></div><span className="preview-number">{String(videoJobs.length).padStart(2,"0")}</span></div>
                {videoJobs.length? <div className="video-job-list">{videoJobs.map(job=><article className="video-job-card" key={job.job_id}><div className="video-job-head"><span className={"job-state "+(job.status||"starting")}>{job.status||"starting"}</span><button className="text-button" type="button" disabled={videoRefreshing===job.job_id||["succeeded","failed","canceled"].includes(job.status)} onClick={()=>refreshVideoJob(job.job_id)}>{videoRefreshing===job.job_id?"Checking...":"Refresh status"}</button></div><p>{job.prompt}</p><div className="shot-specs"><div><small>MODEL</small><span>{job.model||"Configured provider"}</span></div><div><small>JOB ID</small><span>{job.job_id}</span></div></div>{job.error&&<div className="engine-error">{job.error}</div>}{job.video_url&&<video className="generated-video" controls preload="metadata" src={job.video_url}/>}</article>)}</div>:<div className="story-placeholder"><div className="placeholder-mark"><Video size={24}/></div><p>Your submitted renders and completed clips will appear here. Video generation runs asynchronously.</p><span>NO VIDEO JOBS YET</span></div>}
              </div>
            </div>
          </section> 
          : active === "Voice studio" ? <section className="voice-workspace">
            <div className="story-intro"><div><div className="eyebrow">09 / VOICE & PERFORMANCE</div><h2>Give every line a performance.</h2><p>Generate dialogue, narration and character reads with a selectable synthetic voice and direction. Keep each take in your voice asset library.</p></div><div className="story-orb"><Headphones size={32}/></div></div>
            <div className="media-layout">
              <form className="story-form" onSubmit={generateSpeech}>
                <div className="story-form-heading"><span>VOICE PERFORMANCE</span><span className="draft-pill">SPEECH SYNTHESIS</span></div>
                <label>DIALOGUE / NARRATION<textarea required maxLength={4096} rows={9} value={speechText} onChange={e=>setSpeechText(e.target.value)} placeholder="Paste a character's dialogue, a narration passage or a voice-over script..."/></label>
                <div className="video-options"><label>VOICE IDENTITY<select value={speechVoice} onChange={e=>setSpeechVoice(e.target.value)}>{["alloy","ash","ballad","coral","echo","fable","onyx","nova","sage","shimmer","verse","marin","cedar"].map(v=><option key={v} value={v}>{v[0].toUpperCase()+v.slice(1)}</option>)}</select></label><label>PERFORMANCE DIRECTION<input value={speechDirection} onChange={e=>setSpeechDirection(e.target.value)} maxLength={1000} placeholder="Warm, restrained, urgent..."/></label></div>
                <button className="primary-button story-submit" type="submit" disabled={speechLoading}><Headphones size={16}/>{speechLoading?"Generating performance...":"Generate voice take"}<ArrowUpRight size={15}/></button>
                {speechError&&<div className="engine-error">{speechError}</div>}
                <p className="story-note">Uses the configured speech API with the main Hifield API key. Each request creates an MP3 file on the engine server. Voice names and available controls depend on the selected speech model; this first adapter sends text, voice and performance instructions. Provider charges may apply.</p>
                <div className="engine-status"><i/>MODEL: { "gpt-4o-mini-tts" } · MP3 OUTPUT</div>
              </form>
              <div className="media-gallery"><div className="story-preview-top"><div><div className="eyebrow">VOICE ASSET LIBRARY</div><h3>Generated performances</h3></div><span className="preview-number">{String(voiceAssets.length).padStart(2,"0")}</span></div>
                {voiceAssets.length?<div className="voice-take-list">{voiceAssets.map(asset=><article className="voice-take-card" key={asset.id}><div className="video-job-head"><span className="job-state succeeded">{asset.voice} · MP3</span><span className="voice-char-count">{asset.characters} chars</span></div><p>{asset.text}</p><audio controls preload="none" src={asset.url}/><div className="voice-take-actions"><button className="text-button" type="button" onClick={()=>{navigator.clipboard?.writeText(asset.url);setToast("Audio URL copied.")}}>Copy audio URL</button><button className="text-button character-remove" type="button" onClick={()=>setVoiceAssets(prev=>prev.filter(item=>item.id!==asset.id))}>Remove</button></div></article>)}</div>:<div className="story-placeholder"><div className="placeholder-mark"><Headphones size={24}/></div><p>Your generated dialogue, character reads and narration will appear here with playable MP3 takes.</p><span>NO VOICE TAKES YET</span></div>}
              </div>
            </div>
          </section>

          : active === "Soundstage" ? <section className="sound-workspace">
            <div className="story-intro"><div><div className="eyebrow">10 / SOUND & MUSIC PRODUCTION</div><h2>Design the sound of your film.</h2><p>Build an original sonic identity, plan score and sound effects, and organize every cue against approved scenes and shots.</p></div><div className="story-orb"><Music size={32}/></div></div>
            <div className="media-layout">
              <form className="story-form" onSubmit={generateSoundPlan}>
                <div className="story-form-heading"><span>SOUND DESIGN BRIEF</span><span className="draft-pill">AI CUE SHEET</span></div>
                <label>PRODUCTION SCOPE<select value={soundFocus} onChange={e=>setSoundFocus(e.target.value)}><option>Full film soundscape</option><option>Original score and music cues</option><option>Sound effects and foley</option><option>Atmosphere and environmental sound</option><option>Trailer sound design</option></select></label>
                <label>SONIC DIRECTION<textarea rows={5} value={soundMood} onChange={e=>setSoundMood(e.target.value)} placeholder="Describe the emotional and sonic identity: instrumentation, textures, rhythm, silence, acoustic character..."/></label>
                <div className="sound-input-context"><div><Check size={13}/> {sceneResult?.scenes?.length||scenes[0]?.content?.scenes?.length||0} scene breakdown items available</div><div><Check size={13}/> {shotResult?.shots?.length||shotPlans[0]?.content?.shots?.length||0} designed shots available</div><div><Check size={13}/> {voiceAssets.length} voice takes available</div></div>
                <button className="primary-button story-submit" type="submit" disabled={soundLoading}><Music size={16}/>{soundLoading?"Composing sound plan...":"Generate sound plan"}<ArrowUpRight size={15}/></button>
                {soundError&&<div className="engine-error">{soundError}</div>}
                <p className="story-note">Uses Hifield's existing sound-plan creative workflow. It generates production instructions and original music/SFX prompts, not finished audio files. Music and sound rendering adapters will connect in a later phase.</p>
              </form>
              <div className="media-gallery"><div className="story-preview-top"><div><div className="eyebrow">DIRECTOR'S SOUND MAP</div><h3>Sound cue board</h3></div><span className="preview-number">{String(soundCues.length).padStart(2,"0")}</span></div>
                {soundResult?<><div className="sound-mix-notes"><b>Recurring sonic motifs</b><p>{(soundResult.recurring_motifs||[]).join(" · ")||"No recurring motifs supplied."}</p><b>Mix strategy</b><p>{(soundResult.mix_strategy||[]).join(" · ")||"No mix notes supplied."}</p></div>
                <div className="sound-cue-list">{soundCues.map((cue,i)=><article className={"sound-cue-card "+(cue.approved?"cue-approved":"")} key={cue.id}><div className="sound-cue-head"><span>{cue.id} · SCENE {cue.scene_number??"—"}</span><label className="cue-approve"><input type="checkbox" checked={!!cue.approved} onChange={e=>setSoundCues(prev=>prev.map((item,index)=>index===i?{...item,approved:e.target.checked}:item))}/> Approved</label></div><div className="sound-cue-type">{cue.cue_type||"sound cue"}</div><h4>{cue.description}</h4><div className="shot-specs"><div><small>IN / OUT</small><span>{cue.in_point||"TBD"} → {cue.out_point||"TBD"}</span></div><div><small>INTENSITY</small><span>{cue.intensity||"Not specified"}</span></div></div>{cue.mix_notes&&<p>{cue.mix_notes}</p>}</article>)}</div>
                <div className="sound-export-row"><button type="button" className="outline-button" onClick={()=>{navigator.clipboard?.writeText(JSON.stringify({sound_plan:soundResult,cues:soundCues},null,2));setToast("Sound plan copied.")}}>Copy cue sheet <ArrowUpRight size={13}/></button><button type="button" className="outline-button" onClick={()=>{const blob=new Blob([JSON.stringify({sound_plan:soundResult,cues:soundCues},null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="hifield-sound-plan.json";a.click();URL.revokeObjectURL(url)}}>Export JSON</button></div></>:<div className="story-placeholder"><div className="placeholder-mark"><Music size={24}/></div><p>Generate a sound plan to create scene-linked music, ambience, foley, effects and silence cues.</p><span>NO SOUND PLAN YET</span></div>}
              </div>
            </div>
          </section>

          : active === "Film editor" ? <section className="film-editor-workspace">
            <div className="story-intro"><div><div className="eyebrow">11 / POST-PRODUCTION</div><h2>Assemble the final cut.</h2><p>Arrange generated footage, voice performances and stills; shape timing, transitions, audio levels and subtitle cues in one editable sequence.</p></div><div className="story-orb"><Film size={32}/></div></div>
            <div className="editor-toolbar"><div><span className="editor-live-dot"/><b>{timeline.length} timeline clips</b><small>{timeline.reduce((n,c)=>n+Math.max(0,c.duration-c.trimIn-c.trimOut),0).toFixed(1)} sec assembled</small></div><div className="sound-export-row"><button className="outline-button" type="button" onClick={exportTimeline} disabled={!timeline.length}>Export edit decision list <ArrowUpRight size={13}/></button><button className="primary-button" type="button" onClick={()=>setActive("Video lab")}>Generate more footage <Video size={14}/></button><button className="primary-button" type="button" onClick={startFilmRender} disabled={renderLoading||!timeline.length}><Film size={14}/>{renderLoading?"Queueing...":"Render final film"}</button></div></div>
            <div className="film-editor-layout">
              <aside className="editor-assets">
                <div className="story-form-heading"><span>PROJECT MEDIA</span><span className="draft-pill">{timelineAssets.length} ASSETS</span></div>
                {timelineAssets.length?timelineAssets.map(asset=><article className="editor-asset" key={asset.id}><div className={"editor-asset-icon "+asset.kind}>{asset.kind==="video"?<Video size={16}/>:asset.kind==="voice"?<Headphones size={16}/>:<ImagePlus size={16}/>}</div><div><b>{asset.label}</b><small>{asset.meta} · {asset.duration}s</small></div><button className="icon-button small" type="button" onClick={()=>addTimelineAsset(asset)} aria-label={"Add "+asset.label}><Plus size={16}/></button></article>):<div className="story-placeholder compact"><p>Generated video, voice and image assets will appear here. Create them in the production labs, then add them to this timeline.</p><span>MEDIA BIN EMPTY</span></div>}
                {soundCues.length>0&&<div className="editor-cue-note"><b>{soundCues.filter(c=>c.approved).length} approved sound cues</b><small>Approved cues are included in the EDL export as editorial references.</small></div>}
              </aside>
              <div className="editor-main">
                <div className="timeline-ruler"><span>SEQUENCE TIMELINE</span><span>00:00 ─────────────────────────────────── {Math.floor(timeline.reduce((n,c)=>n+c.duration-c.trimIn-c.trimOut,0)/60)}:{String(Math.round(timeline.reduce((n,c)=>n+c.duration-c.trimIn-c.trimOut,0)%60)).padStart(2,"0")}</span></div>
                <div className="timeline-track-label"><b>V1</b><span>VIDEO / IMAGE</span></div>
                <div className="timeline-lane">{timeline.filter(c=>c.track==="V1").map(c=><button type="button" key={c.id} className={"timeline-clip "+c.kind+(selectedTimelineId===c.id?" selected":"")} onClick={()=>setSelectedTimelineId(c.id)}><b>{c.label}</b><small>{Math.max(0,c.duration-c.trimIn-c.trimOut).toFixed(1)}s · {c.transition}</small></button>)}{!timeline.some(c=>c.track==="V1")&&<span className="lane-empty">Add video or image assets from the media bin</span>}</div>
                <div className="timeline-track-label"><b>A1</b><span>DIALOGUE / AUDIO</span></div>
                <div className="timeline-lane audio-lane">{timeline.filter(c=>c.track==="A1").map(c=><button type="button" key={c.id} className={"timeline-clip voice"+(selectedTimelineId===c.id?" selected":"")} onClick={()=>setSelectedTimelineId(c.id)}><b>{c.label}</b><small>{Math.max(0,c.duration-c.trimIn-c.trimOut).toFixed(1)}s · {c.volume}% volume</small></button>)}{!timeline.some(c=>c.track==="A1")&&<span className="lane-empty">Add voice takes to the audio lane</span>}</div>
                <div className="timeline-track-label"><b>SFX</b><span>SOUND CUE REFERENCES</span></div>
                <div className="timeline-lane cue-lane">{soundCues.filter(c=>c.approved).map(c=><div className="timeline-cue" key={c.id}><b>{c.id}</b><small>{c.description}</small></div>)}{!soundCues.some(c=>c.approved)&&<span className="lane-empty">Approve cues in Soundstage to include them here</span>}</div>
                {selectedTimelineClip?<div className="clip-inspector"><div className="story-form-heading"><span>CLIP INSPECTOR</span><span className="draft-pill">{selectedTimelineClip.track} · {selectedTimelineClip.kind.toUpperCase()}</span></div><h3>{selectedTimelineClip.label}</h3><div className="clip-controls">
                  <label>TRACK<select value={selectedTimelineClip.track} onChange={e=>updateTimelineClip(selectedTimelineClip.id,{track:e.target.value})}><option value="V1">V1 · Video</option><option value="A1">A1 · Audio</option></select></label>
                  <label>TRIM IN (SEC)<input type="number" min="0" max={Math.max(0,selectedTimelineClip.duration-selectedTimelineClip.trimOut-.1)} step=".1" value={selectedTimelineClip.trimIn} onChange={e=>updateTimelineClip(selectedTimelineClip.id,{trimIn:Math.min(Math.max(0,Number(e.target.value)||0),Math.max(0,selectedTimelineClip.duration-selectedTimelineClip.trimOut-.1))})}/></label>
                  <label>TRIM OUT (SEC)<input type="number" min="0" max={Math.max(0,selectedTimelineClip.duration-selectedTimelineClip.trimIn-.1)} step=".1" value={selectedTimelineClip.trimOut} onChange={e=>updateTimelineClip(selectedTimelineClip.id,{trimOut:Math.min(Math.max(0,Number(e.target.value)||0),Math.max(0,selectedTimelineClip.duration-selectedTimelineClip.trimIn-.1))})}/></label>
                  <label>TRANSITION<select value={selectedTimelineClip.transition} onChange={e=>updateTimelineClip(selectedTimelineClip.id,{transition:e.target.value})}><option value="cut">Hard cut</option><option value="cross-dissolve">Cross dissolve</option><option value="fade-through-black">Fade through black</option><option value="dip-to-white">Dip to white</option></select></label>
                  <label>VOLUME · {selectedTimelineClip.volume}%<input type="range" min="0" max="150" value={selectedTimelineClip.volume} onChange={e=>updateTimelineClip(selectedTimelineClip.id,{volume:Number(e.target.value)})}/></label>
                  <label>FADE IN · {selectedTimelineClip.fadeIn}s<input type="range" min="0" max="5" step=".1" value={selectedTimelineClip.fadeIn} onChange={e=>updateTimelineClip(selectedTimelineClip.id,{fadeIn:Number(e.target.value)})}/></label>
                  <label>FADE OUT · {selectedTimelineClip.fadeOut}s<input type="range" min="0" max="5" step=".1" value={selectedTimelineClip.fadeOut} onChange={e=>updateTimelineClip(selectedTimelineClip.id,{fadeOut:Number(e.target.value)})}/></label>
                  <label className="subtitle-field">SUBTITLE / EDITORIAL NOTE<input value={selectedTimelineClip.subtitle} onChange={e=>updateTimelineClip(selectedTimelineClip.id,{subtitle:e.target.value})} placeholder="Enter subtitle text or editor note"/></label>
                </div><div className="clip-actions"><button type="button" className="outline-button" onClick={()=>moveTimelineClip(selectedTimelineClip.id,-1)}>Move earlier</button><button type="button" className="outline-button" onClick={()=>moveTimelineClip(selectedTimelineClip.id,1)}>Move later</button><button type="button" className="text-button character-remove" onClick={()=>{setTimeline(prev=>prev.filter(c=>c.id!==selectedTimelineClip.id));setSelectedTimelineId("");}}>Remove clip</button></div></div>:<div className="clip-inspector empty-inspector"><p>Select a clip on either track to edit trims, transition, volume, fades and subtitle text.</p></div>}
                {renderError&&<div className="engine-error">{renderError}</div>}
                {renderJob&&<div className="render-status-card"><div><b>RENDER JOB · {renderJob.status?.toUpperCase()}</b><span>{renderJob.message||"Waiting for render worker..."}</span></div><div className="render-progress"><i style={{width:(renderJob.progress||0)+"%"}}/></div>{renderJob.status==="succeeded"&&renderJob.output_url&&<a href={apiBase+renderJob.output_url} target="_blank" rel="noreferrer">Open rendered MP4 <ArrowUpRight size={13}/></a>}{renderJob.status==="failed"&&<small>{renderJob.message}</small>}</div>}
                <div className="editor-footer-note"><Check size={14}/> Timeline and clip settings save in this browser. Render submits the EDL to the server-side FFmpeg worker.</div>
              </div>
            </div>
            <div className="editor-preview"><div><div className="eyebrow">PROGRAM MONITOR</div><h3>Selected source preview</h3></div>{selectedTimelineClip?.kind==="video"?<video controls src={selectedTimelineClip.url}/>:selectedTimelineClip?.kind==="voice"?<audio controls src={selectedTimelineClip.url}/>:selectedTimelineClip?.kind==="image"?<div className="editor-still"><img src={selectedTimelineClip.url} alt={selectedTimelineClip.label}/></div>:<div className="story-placeholder compact"><p>Select a timeline clip to preview its source media.</p><span>NO CLIP SELECTED</span></div>}</div>
            <p className="story-note">The FFmpeg worker renders an MP4 from local Hifield assets. Embedded source-video audio is not mixed yet; timelines and render jobs use local browser storage and single-process server files in this development release.</p>
          </section>
 : active === "Hifield Cloud" ? <HifieldCloud />
 : active === "Assets library" ? <ProjectAssetLibrary apiBase={apiBase} projectId={activeProjectId} projectTitle={projects.find(project => String(project.id) === String(activeProjectId))?.title} />
 : active === "Production Control Center" ? <ProductionControlCenter apiBase={apiBase} onActingTrack={setStageActingTrack} projectId={activeProjectId} />
 : <section className="empty-workspace"><div className="empty-icon"><WandSparkles size={25}/></div><div className="eyebrow">COMING INTO FOCUS</div><h2>{active}</h2><p>This workspace is part of the Hifield production roadmap. Phase 1 establishes the studio foundation; this module will become active as the engine grows.</p><button className="outline-button" onClick={() => setActive("Overview")}>Back to overview <ArrowUpRight size={14}/></button></section>}
        </div>
        <footer className="footer"><span>HIFIELD / CREATIVE SYSTEM <i/> BUILD 001</span><span>A film begins with a feeling.</span></footer>
      </main>

      {showCreate && <div className="modal-backdrop" onMouseDown={e => {if(e.target === e.currentTarget) setShowCreate(false);}}><form className="create-modal" onSubmit={createProject}>
        <div className="modal-top"><div className="modal-symbol"><Sparkles size={19}/></div><button type="button" className="icon-button" onClick={() => setShowCreate(false)} aria-label="Close"><X size={18}/></button></div>
        <div className="eyebrow">YOUR NEXT CINEMATIC IDEA</div><h2>Create a movie project</h2><p className="modal-description">Give your idea a home. You can develop the story and production plan next.</p>
        <label>PROJECT TITLE<input autoFocus required value={projectTitle} onChange={e => setProjectTitle(e.target.value)} placeholder="e.g. The City Beyond Time"/></label>
        <label>GENRE<select value={genre} onChange={e => setGenre(e.target.value)}><option>Science fiction</option><option>Action thriller</option><option>Fantasy</option><option>Drama</option><option>Horror</option><option>Documentary</option><option>Other</option></select></label>
        <label>THE IDEA <span className="optional">OPTIONAL</span><textarea value={logline} onChange={e => setLogline(e.target.value)} placeholder="A sentence or two about the story you want to tell..." rows={3}/></label>
        <div className="modal-actions"><button type="button" className="cancel-button" onClick={() => setShowCreate(false)}>Cancel</button><button className="primary-button" type="submit"><Plus size={15}/> Create project</button></div>
      </form></div>}
      {toast && <div className="toast"><Check size={16}/>{toast}</div>}
    </div>
  );
}

function ProjectCard({ project, onOpen }) {
  return <article className="project-card">
    <button className={`project-art art-${project.tone}`} onClick={onOpen} aria-label={`Open ${project.title}`}><div className="art-grain"/><span className="art-monogram">{project.initials}</span><span className="art-open">OPEN PROJECT <ArrowUpRight size={13}/></span><div className="art-bottom-line"/></button>
    <div className="project-info"><div className="project-meta"><span>{project.genre}</span><span className="project-status"><i/> {project.status}</span></div><h3>{project.title}</h3><div className="project-progress"><div><span>PROJECT PROGRESS</span><b>{project.progress}%</b></div><div className="progress-track"><span style={{width:`${project.progress}%`}}/></div></div><div className="project-updated">{project.updated}<button className="icon-button small"><MoreHorizontal size={17}/></button></div></div>
  </article>;
}

const apiBaseForAuth = (import.meta.env.VITE_HIFIELD_API_URL || "https://zslnvvoknonuxavsbvsc.supabase.co/functions/v1/hifield-api").replace(/\/$/, "");
const aiBaseForAuth = (import.meta.env.VITE_HIFIELD_AI_URL || "https://hifield-ai.haseeb54321riasat.workers.dev").replace(/\/$/, "");
const nativeFetch = window.fetch.bind(window);
let refreshInFlight = null;
window.fetch = async (input, init = {}) => {
  const requestUrl = typeof input === "string" ? input : input.url;
  let parsed;
  try { parsed = new URL(requestUrl, window.location.href); } catch { return nativeFetch(input, init); }
  const apiOrigin = new URL(apiBaseForAuth, window.location.href).origin;
  const isApiRequest = parsed.origin === apiOrigin && parsed.pathname.includes("/api/v1/");
  if (!isApiRequest) return nativeFetch(input, init);
  const aiRoutes = {
    "/api/v1/story/package": "/v1/story/package",
    "/api/v1/studio/run": "/v1/studio/run",
    "/api/v1/media/images": "/v1/media/images",
    "/api/v1/media/speech": "/v1/media/speech",
    "/api/v1/media/videos": "/v1/media/videos"
  };
  const route = Object.entries(aiRoutes).find(([path]) => parsed.pathname.endsWith(path));
  const target = route ? aiBaseForAuth + route[1] : requestUrl;
  const withToken = (token) => {
    const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
    if (token) headers.set("Authorization", "Bearer " + token);
    return { ...init, headers };
  };
  const { data: { session } } = await supabase.auth.getSession();
  let response = await nativeFetch(target, withToken(session?.access_token));
  if (response.status !== 401) return response;
  if (!refreshInFlight) refreshInFlight = supabase.auth.refreshSession().then(({ data, error }) => {
    if (error || !data.session?.access_token) return null;
    return data.session.access_token;
  }).finally(() => { refreshInFlight = null; });
  const refreshed = await refreshInFlight;
  return refreshed ? nativeFetch(target, withToken(refreshed)) : response;
};
createRoot(document.getElementById("root")).render(<AuthGate apiBase={apiBaseForAuth}><App /></AuthGate>);
