import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const CAMERA_PRESETS = {
  director: { label: "Director auto-frame", distance: 8.5, height: 4.1, fov: 42, targetHeight: 1.0 },
  wide: { label: "Wide master", distance: 12, height: 5.4, fov: 52, targetHeight: 0.9 },
  two_shot: { label: "Two shot", distance: 7.2, height: 3.2, fov: 38, targetHeight: 1.0 },
  medium: { label: "Medium coverage", distance: 5.2, height: 2.6, fov: 34, targetHeight: 1.15 },
  close_up: { label: "Close-up", distance: 3.2, height: 2.1, fov: 27, targetHeight: 1.45 },
  over_shoulder: { label: "Over shoulder", distance: 4.8, height: 2.8, fov: 32, targetHeight: 1.2 },
  speaker_follow: { label: "Reactive speaker follow", distance: 4.0, height: 2.4, fov: 34, targetHeight: 1.3 },
};

function Stage3D({ choreography, characterAssets = [], facialAnimation, interactionReport, cameraPath, onSaveCameraPath }) {
  const mountRef = useRef(null);
  const [time, setTime] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [cameraShot, setCameraShot] = useState("director");
  const [manualCameraPath, setManualCameraPath] = useState(null);
  const [manualPathEnabled, setManualPathEnabled] = useState(false);
  const activeCameraPath = cameraPath || (manualPathEnabled ? manualCameraPath : null);
  const [runtime, setRuntime] = useState({});
  const [reactiveReport, setReactiveReport] = useState(null);
  const [reactiveJson, setReactiveJson] = useState("");
  const [reactiveError, setReactiveError] = useState("");
  const duration = Math.max(0.1, Number(cameraPath?.duration_seconds)||0, Number(choreography?.duration_seconds)||0, Number(facialAnimation?.duration_seconds)||0, ...characterAssets.map(a=>Number(a.retarget?.duration_seconds)||0), 5);
  const actors = interactionReport?.actors?.length ? interactionReport.actors : choreography?.actors?.length ? choreography.actors : characterAssets.map(a=>({character_name:a.characterName,initial_stage_position:{x:0,z:0},keyframes:[]}));
  const actorKey = useMemo(() => actors.map(a => a.character_name).join("|"), [actors]);
  const interactionKey = interactionReport?.solve_id || "";
  const assetKey = useMemo(() => JSON.stringify(characterAssets.map(a=>({name:a.characterName,url:a.modelUrl,retargetId:a.retarget?.retarget_id,retargetFrames:a.retarget?.frame_count||a.retarget?.keyframes?.length||0,faceId:a.facialAnimation?.animation_id,faceFrames:a.facialAnimation?.keyframe_count||a.facialAnimation?.keyframes?.length||0}))), [characterAssets]);

  useEffect(() => { setTime(0); setPlaying(false); }, [choreography, assetKey]);
  useEffect(() => {
    if (!playing) return undefined;
    const started = Date.now(), initial = time;
    const timer = window.setInterval(() => {
      const next = initial + (Date.now() - started) / 1000;
      if (next >= duration) { setTime(duration); setPlaying(false); }
      else setTime(next);
    }, 33);
    return () => window.clearInterval(timer);
  }, [playing, duration]);

  useEffect(() => {
    const host = mountRef.current;
    if (!host) return undefined;
    const scene = new THREE.Scene(); scene.background = new THREE.Color("#0a111b"); scene.fog = new THREE.Fog("#0a111b",18,42);
    const camera = new THREE.PerspectiveCamera(42,host.clientWidth/Math.max(1,host.clientHeight),0.1,100); camera.position.set(7,7,9);
    const renderer = new THREE.WebGLRenderer({antialias:true,alpha:false}); renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2)); renderer.setSize(host.clientWidth,host.clientHeight); renderer.shadowMap.enabled=true; renderer.shadowMap.type=THREE.PCFSoftShadowMap; renderer.outputColorSpace=THREE.SRGBColorSpace; renderer.toneMapping=THREE.ACESFilmicToneMapping; host.appendChild(renderer.domElement);
    const controls = new OrbitControls(camera,renderer.domElement); controls.target.set(0,0.8,0); controls.enableDamping=true; controls.maxPolarAngle=Math.PI*0.49; controls.minDistance=2; controls.maxDistance=24;
    scene.add(new THREE.HemisphereLight(0xc8ddff,0x20202c,2.1));
    const key=new THREE.DirectionalLight(0xffc1a8,3.2);key.position.set(-4,8,5);key.castShadow=true;scene.add(key);
    const rim=new THREE.PointLight(0x8e9dff,18,18);rim.position.set(4,4,-4);scene.add(rim);
    const floor=new THREE.Mesh(new THREE.PlaneGeometry(24,18),new THREE.MeshStandardMaterial({color:"#121d2a",roughness:0.86,metalness:0.08}));floor.rotation.x=-Math.PI/2;floor.receiveShadow=true;scene.add(floor);
    const grid=new THREE.GridHelper(24,24,0x516176,0x263647);grid.position.y=0.012;scene.add(grid);
    const safeFrame=new THREE.Mesh(new THREE.BoxGeometry(7.8,0.025,4.6),new THREE.MeshBasicMaterial({color:0xff8d70,wireframe:true,transparent:true,opacity:0.48}));safeFrame.position.set(0,0.03,0);scene.add(safeFrame);
    const cameraMarker=new THREE.Group();
    const body=new THREE.Mesh(new THREE.BoxGeometry(0.65,0.42,0.45),new THREE.MeshStandardMaterial({color:"#d8e1ec",metalness:0.55,roughness:0.35}));
    const lens=new THREE.Mesh(new THREE.CylinderGeometry(0.15,0.15,0.28,20),new THREE.MeshStandardMaterial({color:"#ff896b",metalness:0.4}));lens.rotation.x=Math.PI/2;lens.position.z=-0.31;cameraMarker.add(body,lens);scene.add(cameraMarker);
    const actorGroups=actors.map((actor,index)=>{
      const group=new THREE.Group(), color=index%2===0?"#ff8b6b":"#9c91ff";
      const material=new THREE.MeshStandardMaterial({color,roughness:0.58}),dark=new THREE.MeshStandardMaterial({color:"#202a39",roughness:0.72}),fallback=new THREE.Group();
      const torso=new THREE.Mesh(new THREE.CapsuleGeometry(0.28,0.62,5,10),material);torso.position.y=1.12;torso.castShadow=true;fallback.add(torso);
      const head=new THREE.Mesh(new THREE.SphereGeometry(0.22,18,14),new THREE.MeshStandardMaterial({color:"#e6c4ad",roughness:0.8}));head.position.y=1.72;head.castShadow=true;fallback.add(head);
      for(const side of [-1,1]){const leg=new THREE.Mesh(new THREE.CapsuleGeometry(0.095,0.58,4,8),dark);leg.position.set(side*0.13,0.43,0);leg.castShadow=true;fallback.add(leg);const arm=new THREE.Mesh(new THREE.CapsuleGeometry(0.075,0.48,4,8),material);arm.position.set(side*0.37,1.14,0);arm.rotation.z=side*-0.12;arm.castShadow=true;fallback.add(arm);}
      group.add(fallback);
      const marker=new THREE.Mesh(new THREE.CircleGeometry(0.55,32),new THREE.MeshBasicMaterial({color,transparent:true,opacity:0.14,side:THREE.DoubleSide}));marker.rotation.x=-Math.PI/2;marker.position.y=0.025;group.add(marker);
      const ring=new THREE.Mesh(new THREE.TorusGeometry(0.48,0.018,6,40),new THREE.MeshBasicMaterial({color}));ring.rotation.x=Math.PI/2;ring.position.y=0.04;group.add(ring);
      const canvas=document.createElement("canvas");canvas.width=512;canvas.height=96;const ctx=canvas.getContext("2d");ctx.fillStyle="#f1f4fa";ctx.font="bold 34px sans-serif";ctx.textAlign="center";ctx.fillText(actor.character_name||"Actor",256,58);
      const label=new THREE.Sprite(new THREE.SpriteMaterial({map:new THREE.CanvasTexture(canvas),transparent:true,depthTest:false}));label.scale.set(2.4,0.45,1);label.position.y=2.2;group.add(label);scene.add(group);
      const asset=characterAssets.find(a=>(a.characterName||"").toLowerCase()===(actor.character_name||"").toLowerCase());
      const interactionMarkers={};
      ["left_arm_elbow","left_arm_wrist","right_arm_elbow","right_arm_wrist","left_foot","right_foot"].forEach((key,markerIndex)=>{
        const marker=new THREE.Mesh(new THREE.SphereGeometry(0.055,10,8),new THREE.MeshBasicMaterial({color:markerIndex%2?"#ffe39a":"#ff8b6b"}));
        marker.visible=false;scene.add(marker);interactionMarkers[key]=marker;
      });
      return {group,fallback,fallbackHead:head,actor,index,asset,modelRoot:null,basePosition:new THREE.Vector3(),bones:{},boneBase:{},morphMeshes:[],gazeObjects:{},interactionMarkers,status:asset?"Loading GLB":"Procedural stand-in"};
    });
    let disposed=false,raf=0;
    actorGroups.forEach(record=>{
      if(!record.asset?.modelUrl)return;
      new GLTFLoader().load(record.asset.modelUrl,gltf=>{
        if(disposed)return;
        const root=gltf.scene,bounds=new THREE.Box3().setFromObject(root),size=bounds.getSize(new THREE.Vector3()),center=bounds.getCenter(new THREE.Vector3());
        root.position.sub(center);const scale=1.9/Math.max(size.y,0.001);root.scale.setScalar(scale);root.position.y=-(bounds.min.y-center.y)*scale;
        root.traverse(object=>{
          if(object.isSkinnedMesh||object.isMesh){object.castShadow=true;object.receiveShadow=true;if(object.morphTargetDictionary)record.morphMeshes.push(object);}
          if(object.isBone)record.bones[object.name]=object;
          if(object.name==="Hifield_Iris_L"||object.name==="Hifield_Iris_R"){
            const side=object.name.endsWith("_L")?"L":"R";
            record.gazeObjects[side]={object,basePosition:object.position.clone()};
          }
        });
        record.modelRoot=root;record.basePosition.copy(root.position);Object.entries(record.bones).forEach(([name,bone])=>{record.boneBase[name]=bone.rotation.clone();});record.fallback.visible=false;record.group.add(root);record.status="Rigged GLB · "+Object.keys(record.bones).length+" bones";
        if(!disposed)setRuntime(current=>({...current,[record.actor.character_name]:record.status+" · "+record.morphMeshes.reduce((n,m)=>n+Object.keys(m.morphTargetDictionary||{}).length,0)+" morphs"}));
      },undefined,()=>{record.status="GLB failed · stand-in retained";if(!disposed)setRuntime(current=>({...current,[record.actor.character_name]:record.status}));});
    });
    const resize=()=>{const w=host.clientWidth,h=Math.max(300,host.clientHeight);camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h);};
    const observer=new ResizeObserver(resize);observer.observe(host);
    host.__hifieldActors=actorGroups;host.__hifieldCamera={camera,controls,cameraMarker};
    const animate=()=>{raf=requestAnimationFrame(animate);controls.update();renderer.render(scene,camera);};animate();
    return ()=>{disposed=true;cancelAnimationFrame(raf);observer.disconnect();controls.dispose();scene.traverse(obj=>{if(obj.geometry)obj.geometry.dispose();if(obj.material)(Array.isArray(obj.material)?obj.material:[obj.material]).forEach(m=>{Object.values(m).forEach(v=>{if(v?.isTexture)v.dispose();});m.dispose();});});renderer.dispose();if(renderer.domElement.parentNode===host)host.removeChild(renderer.domElement);delete host.__hifieldActors;delete host.__hifieldCamera;};
  },[actorKey,assetKey,interactionKey]);

  useEffect(()=>{
    const host=mountRef.current,groups=host?.__hifieldActors||[];
    groups.forEach(({group,actor,index,asset,modelRoot,basePosition,bones,boneBase,fallbackHead,morphMeshes,gazeObjects,interactionMarkers})=>{
      const frames=actor.keyframes||[];let frame=frames[0]||{};
      for(const candidate of frames){if(Number(candidate.time_seconds||0)<=time)frame=candidate;else break;}
      const pos=frame.stage_position||actor.initial_stage_position||{x:index?1.1:-1.1,z:0};group.position.set(Number(pos.x||0),0,Number(pos.z||0));
      const facing=Number(frame.facing_degrees??actor.facing_degrees??(index?-90:90));
      const directives=reactiveReport?.actor_directives?.[actor.character_name]||[];
      const active=directives.filter(d=>time>=Number(d.time_seconds||0)&&time<=Number(d.time_seconds||0)+Number(d.duration_seconds||0)).sort((a,b)=>Number(b.intensity||0)-Number(a.intensity||0))[0];
      let reactionGain=0, targetYaw=0, targetPitch=0;
      if(active){
        const elapsed=time-Number(active.time_seconds||0), span=Math.max(0.1,Number(active.duration_seconds||1));
        const envelope=Math.min(1,Math.max(0.15,1-elapsed/span*0.7));
        reactionGain=THREE.MathUtils.clamp(Number(active.intensity||0.5)*envelope,0,1);
        if(active.attention_target){
          const targetRecord=groups.find(other=>other.actor.character_name===active.attention_target);
          if(targetRecord){const delta=targetRecord.group.position.clone().sub(group.position);targetYaw=Math.atan2(delta.x,delta.z)-THREE.MathUtils.degToRad(facing);}
        }
        if(active.posture==="forward")targetPitch=-0.08*reactionGain;
        if(active.posture==="withdrawn")targetPitch=0.07*reactionGain;
        if(active.gesture==="defensive"||active.gesture==="withdraw")targetPitch+=0.04*reactionGain;
      }
      group.rotation.y=THREE.MathUtils.degToRad(facing)+THREE.MathUtils.clamp(targetYaw,-0.9,0.9)*reactionGain;
      if(fallbackHead){fallbackHead.rotation.y=THREE.MathUtils.clamp(targetYaw,-0.65,0.65)*reactionGain;fallbackHead.rotation.x=targetPitch;}
      Object.entries(bones||{}).forEach(([name,bone])=>{
        if(!/head|neck/i.test(name))return;
        const base=boneBase?.[name];if(base){bone.rotation.y=base.y+THREE.MathUtils.clamp(targetYaw,-0.65,0.65)*reactionGain;bone.rotation.x=base.x+targetPitch;}
      });
      const speaking=frame.dialogue_state==="speaking";group.children.forEach(child=>{if(child.isMesh&&child.geometry?.type==="TorusGeometry")child.material.color.set(speaking?"#fff0a6":(index%2?"#9c91ff":"#ff8b6b"));});
      Object.values(interactionMarkers||{}).forEach(marker=>{marker.visible=false;});
      Object.entries(frame.interaction_joints||{}).forEach(([arm,solve])=>{
        ["elbow","wrist"].forEach(point=>{
          const marker=interactionMarkers?.[arm+"_"+point],value=solve?.[point];
          if(marker&&Array.isArray(value)){marker.position.set(Number(value[0]),Number(value[1]),Number(value[2]));marker.visible=true;}
        });
      });
      Object.entries(frame.foot_contacts||{}).forEach(([side,contact])=>{
        const marker=interactionMarkers?.[side+"_foot"];
        if(marker&&contact?.locked&&Array.isArray(contact.position)){marker.position.set(...contact.position);marker.visible=true;}
      });
      const motionFrames=asset?.retarget?.keyframes||[];if(modelRoot&&motionFrames.length){let motion=motionFrames[0];for(const candidate of motionFrames){if(Number(candidate.time_seconds||0)<=time)motion=candidate;else break;}
        const move=motion.root_translation_y_up||[0,0,0];modelRoot.position.set(basePosition.x+Number(move[0]||0),basePosition.y+Number(move[1]||0),basePosition.z+Number(move[2]||0));
        const rot=motion.root_rotation_y_up||[0,0,0];modelRoot.rotation.set(Number(rot[0]||0),Number(rot[1]||0),Number(rot[2]||0));
        Object.entries(motion.bone_rotation_euler_y_up||{}).forEach(([name,angles])=>{const bone=bones[name];if(bone&&Array.isArray(angles)&&angles.length===3)bone.rotation.set(Number(angles[0]),Number(angles[1]),Number(angles[2]));});
      }
      const faceTrack=((facialAnimation?.character_name||"").toLowerCase()===(actor.character_name||"").toLowerCase()?facialAnimation:null)||asset?.facialAnimation;
      const faceFrames=faceTrack?.keyframes||[];if((faceFrames.length||asset?.facialPreview?.channels)&&morphMeshes.length){let face=faceFrames[0]||{};for(const candidate of faceFrames){if(Number(candidate.time_seconds||0)<=time)face=candidate;else break;}
        const channels=face.facial_channels||face.shape_keys||face.channels||face.blendshapes||{};
        const preview=asset?.facialPreview?.channels||{};
        const effectiveChannels={...channels,...preview};
        const aliases={
          jaw_open:["jawOpen","Jaw_Open","jaw_open","viseme_aa"],
          mouth_wide:["mouthWide","Mouth_Wide","mouth_wide","viseme_ih"],
          mouth_round:["mouthRound","Mouth_Round","mouth_round","viseme_ou"],
          mouth_closed:["mouthClosed","Mouth_Closed","mouth_closed","viseme_mbp"],
          mouth_pucker:["mouthPucker","Mouth_Pucker","mouth_pucker"],
          mouth_funnel:["mouthFunnel","Mouth_Funnel","mouth_funnel"],
          lip_press:["mouthPress","Mouth_Press","lip_press"],
          tongue_out:["tongueOut","Tongue_Out","tongue_out"],
          lower_lip_down:["mouthLowerDownLeft","mouthLowerDownRight","Lower_Lip_Down","lower_lip_down"],
          teeth_show:["Teeth_Show","teeth_show"],
          smile:["Smile","smile"],frown:["Frown","frown"],smirk:["Smirk","smirk"],
          brow_raise:["Brow_Raise","brow_raise","browInnerUp"],
          brow_furrow:["Brow_Furrow","brow_furrow","browDownLeft","browDownRight"],
          cheek_raise:["Cheek_Raise","cheek_raise","cheekSquintLeft","cheekSquintRight"],
          eye_squint:["Eye_Squint","eye_squint","eyeSquintLeft","eyeSquintRight"],
          eye_wide:["Eye_Wide","eye_wide","eyeWideLeft","eyeWideRight"],
          nose_wrinkle:["Nose_Wrinkle","nose_wrinkle","noseSneerLeft","noseSneerRight"],
          upper_lip_raise:["Upper_Lip_Raise","upper_lip_raise"],
          jaw_tension:["Jaw_Tension","jaw_tension"],
          "blink.L":["Blink_L","blink.L","eyeBlinkLeft"],
          "blink.R":["Blink_R","blink.R","eyeBlinkRight"],
        };
        morphMeshes.forEach(mesh=>Object.entries(mesh.morphTargetDictionary||{}).forEach(([name,index])=>{
          let key=Object.keys(aliases).find(k=>aliases[k].includes(name))||name;
          if(name==="Blink"&&mesh.name==="Hifield_Eye_L")key="blink.L";
          if(name==="Blink"&&mesh.name==="Hifield_Eye_R")key="blink.R";
          if(effectiveChannels[key]!==undefined)mesh.morphTargetInfluences[index]=THREE.MathUtils.clamp(Number(effectiveChannels[key]),0,1);
          else if(effectiveChannels[name]!==undefined)mesh.morphTargetInfluences[index]=THREE.MathUtils.clamp(Number(effectiveChannels[name]),0,1);
        }));
        const gaze=face.body_channels||face.gaze||{};
        Object.values(gazeObjects||{}).forEach(({object,basePosition})=>{
          const gx=THREE.MathUtils.clamp(Number(gaze.gaze_x)||0,-1,1);
          const gy=THREE.MathUtils.clamp(Number(gaze.gaze_y)||0,-1,1);
          object.position.set(basePosition.x+gx*0.035,basePosition.y+gy*0.035,basePosition.z);
        });
      }
    });
    const director=host?.__hifieldCamera;if(!director)return;
    if(activeCameraPath?.keyframes?.length>=2){
      const frames=activeCameraPath.keyframes;
      const pathTime=Math.min(Number(activeCameraPath.duration_seconds)||duration,Math.max(0,time));
      let left=frames[0],right=frames[frames.length-1];
      for(let i=0;i<frames.length-1;i++){if(pathTime>=Number(frames[i].time_seconds)&&pathTime<=Number(frames[i+1].time_seconds)){left=frames[i];right=frames[i+1];break;}}
      const span=Math.max(0.0001,Number(right.time_seconds)-Number(left.time_seconds));
      const raw=Math.max(0,Math.min(1,(pathTime-Number(left.time_seconds))/span));
      const t=raw*raw*(3-2*raw);
      const blend=(a,b)=>a.map((v,i)=>Number(v)+(Number(b[i])-Number(v))*t);
      const position=blend(left.position,right.position),target=blend(left.target,right.target);
      director.camera.position.set(...position);director.controls.target.set(...target);
      director.camera.fov=THREE.MathUtils.clamp(Number(left.fov)+(Number(right.fov)-Number(left.fov))*t,18,90);
      director.camera.updateProjectionMatrix();director.camera.lookAt(director.controls.target);
      director.cameraMarker.position.copy(director.camera.position);director.cameraMarker.lookAt(director.controls.target);
    }else if(cameraShot==="speaker_follow"&&reactiveReport){
      const activeSpeaker=groups.find(record=>(reactiveReport.actor_directives?.[record.actor.character_name]||[]).some(d=>d.type==="speaking_attention"&&time>=Number(d.time_seconds||0)&&time<=Number(d.time_seconds||0)+Number(d.duration_seconds||0)));
      if(activeSpeaker){
        const target=activeSpeaker.group.position.clone().add(new THREE.Vector3(0,1.35,0));
        const cameraPosition=activeSpeaker.group.position.clone().add(new THREE.Vector3(2.8,2.0,3.8));
        director.camera.fov=CAMERA_PRESETS.speaker_follow.fov;director.camera.updateProjectionMatrix();
        director.camera.position.lerp(cameraPosition,0.16);director.controls.target.lerp(target,0.2);
      }else{
        const center=groups.length?groups.reduce((v,g)=>v.add(g.group.position),new THREE.Vector3()).multiplyScalar(1/groups.length):new THREE.Vector3();
        director.camera.position.lerp(center.clone().add(new THREE.Vector3(4,2.5,5)),0.12);
        director.controls.target.lerp(center.clone().add(new THREE.Vector3(0,1.1,0)),0.16);
      }
      director.cameraMarker.position.copy(director.camera.position);director.cameraMarker.lookAt(director.controls.target);
    }else{
      const preset=CAMERA_PRESETS[cameraShot]||CAMERA_PRESETS.director;
      const positions=groups.map(g=>g.group.position.clone());
      const center=positions.length?positions.reduce((v,p)=>v.add(p),new THREE.Vector3()).multiplyScalar(1/positions.length):new THREE.Vector3();
      const spread=positions.length>1?Math.max(...positions.map(p=>p.distanceTo(center))):0;
      const distance=preset.distance+(cameraShot==="director"?spread*1.4:0);
      let target=center.clone();target.y=preset.targetHeight;
      let cameraPosition=new THREE.Vector3(center.x+distance*0.55,preset.height,center.z+distance);
      if(cameraShot==="over_shoulder"&&positions.length>1){cameraPosition=positions[0].clone().add(new THREE.Vector3(1.1,2.4,2.8));target=positions[1].clone().add(new THREE.Vector3(0,1.2,0));}
      if(cameraShot==="close_up"&&positions.length){target=positions[0].clone().add(new THREE.Vector3(0,1.35,0));}
      director.camera.fov=preset.fov;director.camera.updateProjectionMatrix();director.camera.position.lerp(cameraPosition,0.18);director.controls.target.lerp(target,0.18);director.cameraMarker.position.copy(director.camera.position);director.cameraMarker.lookAt(director.controls.target);
    }
  },[time,choreography,assetKey,interactionKey,facialAnimation,cameraShot,runtime,activeCameraPath,duration,reactiveReport]);

  return <div className="stage3d-shell">
    <div className="stage3d-canvas" ref={mountRef}/>
    <div className="stage3d-hud"><span>LIVE DIGITAL ACTOR STAGE</span><span>{actors.length} ACTORS · {characterAssets.length} RIGGED ASSETS{interactionReport?" · INTERACTION SOLVED":""}{reactiveReport?" · REACTIVE ACTING":""}</span><span>ORBIT · PAN · ZOOM</span></div>
    <details className="stage3d-reactive-import"><summary>REACTIVE ACTING · {reactiveReport?.summary?.directive_count||0} DIRECTIVES</summary><p className="story-note">Paste a saved reactive choreography report from the Production Console. Active attention cues drive actor facing and head/neck orientation during playback.</p><textarea rows={4} value={reactiveJson} onChange={e=>setReactiveJson(e.target.value)} placeholder="Paste the complete saved reactive choreography JSON report here"/><div className="stage3d-reactive-actions"><button type="button" onClick={()=>{try{const parsed=JSON.parse(reactiveJson);if(parsed.format!=="hifield_reactive_choreography_v1"||!parsed.actor_directives)throw new Error("This is not a Hifield reactive choreography report.");setReactiveReport(parsed);setReactiveError("");}catch(error){setReactiveError(error.message||"Invalid JSON report.");}}}>Load reactive performance</button><button type="button" onClick={()=>{setReactiveReport(null);setReactiveJson("");setReactiveError("");}}>Clear</button></div>{reactiveError&&<p className="stage3d-reactive-error">{reactiveError}</p>}</details>
    <div className="stage3d-director-controls">
      <label>CAMERA DIRECTOR<select value={cameraShot} onChange={e=>{setCameraShot(e.target.value);setManualPathEnabled(false);}}>{Object.entries(CAMERA_PRESETS).map(([key,p])=><option key={key} value={key}>{p.label}</option>)}</select></label>
      <button type="button" onClick={()=>setPlaying(v=>!v)}>{playing?"Pause performance":"Play performance"}</button>
      <button type="button" onClick={()=>{setTime(0);setPlaying(false);}}>Reset</button>
      <button type="button" onClick={()=>{const view=mountRef.current?.__hifieldCamera;if(!view)return;const frame={time_seconds:Number(time.toFixed(3)),position:view.camera.position.toArray().map(v=>Number(v.toFixed(4))),target:view.controls.target.toArray().map(v=>Number(v.toFixed(4))),fov:Number(view.camera.fov.toFixed(2))};setManualCameraPath(current=>{const frames=current?.keyframes?.filter(k=>Math.abs(k.time_seconds-frame.time_seconds)>0.02)||[];return {format:"hifield_camera_path_v1",path_id:current?.path_id||"manual-stage-"+Date.now(),movement:"manual",duration_seconds:duration,keyframes:[...frames,frame].sort((a,b)=>a.time_seconds-b.time_seconds)};});setManualPathEnabled(true);}}>Capture camera keyframe</button>
      <button type="button" disabled={(manualCameraPath?.keyframes?.length||0)<2} onClick={()=>onSaveCameraPath?.(manualCameraPath)}>Save captured camera path</button>
      <button type="button" onClick={()=>{setManualCameraPath(null);setManualPathEnabled(false);}}>Clear manual path</button>
    </div>
    <div className="stage3d-timeline"><label>SCENE TIME <b>{time.toFixed(1)}s</b></label><input aria-label="Scene preview time" type="range" min="0" max={duration} step="0.1" value={Math.min(time,duration)} onChange={e=>{setPlaying(false);setTime(Number(e.target.value));}}/><span>{duration.toFixed(1)}s</span></div>
    <div className="stage3d-legend">{actors.map((actor,i)=><span key={actor.character_name}><i className={i%2?"violet":"coral"}/>{actor.character_name}</span>)}</div>
    <div className="stage3d-diagnostics"><b>CHARACTER RUNTIME</b>{actors.map((actor,i)=><span key={actor.character_name}>{actor.character_name}: {runtime[actor.character_name]|| (characterAssets.some(a=>a.characterName===actor.character_name)?"Loading GLB…":"Procedural stand-in")}</span>)}<span>Director camera: {activeCameraPath?"Animated camera path · "+(activeCameraPath.movement||"manual") : CAMERA_PRESETS[cameraShot].label} · {activeCameraPath?.keyframes?.length||0} path keyframes.</span><span>Retarget and facial tracks are evaluated independently per actor when attached in Character Lab.</span><span>Active facial acting: {facialAnimation?.facial_performance?.beats?.length||0} authored emotion beats · {facialAnimation?.phoneme_timeline?.phoneme_count||0} estimated phones. Visible deformation depends on rig morph targets.</span>{interactionReport&&<span>Interaction solve: {interactionReport.diagnostics?.collision_corrections||0} collision corrections · {interactionReport.diagnostics?.hand_reach_solves||0} hand reach samples · {interactionReport.diagnostics?.balance_warnings||0} reach/balance warnings · contact markers shown.</span>}</div>
    <p className="story-note">Multiple rigged GLBs can be loaded by matching actor names. Camera paths interpolate position, look target and field of view. Camera safety diagnostics report actor safe-frame coverage and supplied obstruction proxies; focus distance remains advisory and mesh-level occlusion/depth-of-field are not enabled.</p>
  </div>;
}
export default Stage3D;
