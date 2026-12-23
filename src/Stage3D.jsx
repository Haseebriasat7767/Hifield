import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

function Stage3D({ choreography, characterAsset, facialAnimation }) {
  const mountRef = useRef(null);
  const [time, setTime] = useState(0);
  const [modelStatus, setModelStatus] = useState("Procedural actors");
  const duration = Math.max(0.1, Number(choreography?.duration_seconds) || Number(characterAsset?.retarget?.duration_seconds) || 5);
  const actors = choreography?.actors?.length ? choreography.actors : [
    { character_name: characterAsset?.characterName || "Character A", initial_stage_position: { x: 0, z: 0 }, keyframes: [] }
  ];
  const actorKey = useMemo(() => actors.map(a => a.character_name).join("|"), [actors]);

  useEffect(() => { setTime(0); }, [choreography, characterAsset?.retarget]);
  useEffect(() => {
    const host = mountRef.current;
    if (!host) return undefined;
    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#0a111b");
    scene.fog = new THREE.Fog("#0a111b", 18, 42);
    const camera = new THREE.PerspectiveCamera(42, host.clientWidth / Math.max(1, host.clientHeight), 0.1, 100);
    camera.position.set(7, 7, 9);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(host.clientWidth, host.clientHeight);
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    host.appendChild(renderer.domElement);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0.8, 0); controls.enableDamping = true;
    controls.maxPolarAngle = Math.PI * 0.49; controls.minDistance = 3; controls.maxDistance = 22;
    scene.add(new THREE.HemisphereLight(0xc8ddff, 0x20202c, 2.1));
    const key = new THREE.DirectionalLight(0xffc1a8, 3.2); key.position.set(-4, 8, 5); key.castShadow = true; scene.add(key);
    const rim = new THREE.PointLight(0x8e9dff, 18, 18); rim.position.set(4, 4, -4); scene.add(rim);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(24, 18), new THREE.MeshStandardMaterial({ color: "#121d2a", roughness: 0.86, metalness: 0.08 }));
    floor.rotation.x = -Math.PI / 2; floor.receiveShadow = true; scene.add(floor);
    const grid = new THREE.GridHelper(24, 24, 0x516176, 0x263647); grid.position.y = 0.012; scene.add(grid);
    const safeFrame = new THREE.Mesh(new THREE.BoxGeometry(7.8, 0.025, 4.6), new THREE.MeshBasicMaterial({ color: 0xff8d70, wireframe: true, transparent: true, opacity: 0.48 }));
    safeFrame.position.set(0, 0.03, 0); scene.add(safeFrame);
    const cameraMarker = new THREE.Group();
    const cameraBody = new THREE.Mesh(new THREE.BoxGeometry(0.65, 0.42, 0.45), new THREE.MeshStandardMaterial({ color: "#d8e1ec", metalness: 0.55, roughness: 0.35 }));
    const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.15, 0.15, 0.28, 20), new THREE.MeshStandardMaterial({ color: "#ff896b", metalness: 0.4 }));
    lens.rotation.x = Math.PI / 2; lens.position.z = -0.31; cameraMarker.add(cameraBody, lens); cameraMarker.position.set(0, 0.55, 6.2); scene.add(cameraMarker);

    const actorGroups = actors.map((actor, index) => {
      const group = new THREE.Group();
      const color = index % 2 === 0 ? "#ff8b6b" : "#9c91ff";
      const material = new THREE.MeshStandardMaterial({ color, roughness: 0.58 });
      const dark = new THREE.MeshStandardMaterial({ color: "#202a39", roughness: 0.72 });
      const fallback = new THREE.Group();
      const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.28, 0.62, 5, 10), material); torso.position.y = 1.12; torso.castShadow = true; fallback.add(torso);
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.22, 18, 14), new THREE.MeshStandardMaterial({ color: "#e6c4ad", roughness: 0.8 })); head.position.y = 1.72; head.castShadow = true; fallback.add(head);
      for (const side of [-1, 1]) {
        const leg = new THREE.Mesh(new THREE.CapsuleGeometry(0.095, 0.58, 4, 8), dark); leg.position.set(side * 0.13, 0.43, 0); leg.castShadow = true; fallback.add(leg);
        const arm = new THREE.Mesh(new THREE.CapsuleGeometry(0.075, 0.48, 4, 8), material); arm.position.set(side * 0.37, 1.14, 0); arm.rotation.z = side * -0.12; arm.castShadow = true; fallback.add(arm);
      }
      group.add(fallback);
      const marker = new THREE.Mesh(new THREE.CircleGeometry(0.55, 32), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.14, side: THREE.DoubleSide }));
      marker.rotation.x = -Math.PI / 2; marker.position.y = 0.025; group.add(marker);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.48, 0.018, 6, 40), new THREE.MeshBasicMaterial({ color })); ring.rotation.x = Math.PI / 2; ring.position.y = 0.04; group.add(ring);
      const canvas = document.createElement("canvas"); canvas.width = 512; canvas.height = 96;
      const ctx = canvas.getContext("2d"); ctx.fillStyle = "#f1f4fa"; ctx.font = "bold 34px sans-serif"; ctx.textAlign = "center"; ctx.fillText(actor.character_name || "Actor", 256, 58);
      const texture = new THREE.CanvasTexture(canvas);
      const label = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false }));
      label.scale.set(2.4, 0.45, 1); label.position.y = 2.2; group.add(label);
      scene.add(group);
      return { group, fallback, actor, index, modelRoot: null, modelBasePosition: new THREE.Vector3(), bones: {}, morphMeshes: [] };
    });

    let disposed = false, raf = 0;
    const selected = actorGroups.find(a => (a.actor.character_name || "").toLowerCase() === (characterAsset?.characterName || "").toLowerCase()) || actorGroups[0];
    if (characterAsset?.modelUrl && selected) {
      setModelStatus("Loading rigged GLB…");
      new GLTFLoader().load(characterAsset.modelUrl, gltf => {
        if (disposed) { gltf.scene.traverse(o => { if(o.geometry)o.geometry.dispose(); }); return; }
        const root = gltf.scene;
        const bounds = new THREE.Box3().setFromObject(root);
        const size = bounds.getSize(new THREE.Vector3());
        const center = bounds.getCenter(new THREE.Vector3());
        root.position.sub(center);
        const scale = 1.9 / Math.max(size.y, 0.001);
        root.scale.setScalar(scale);
        root.position.y = -(bounds.min.y - center.y) * scale;
        root.traverse(object => {
          if (object.isSkinnedMesh || object.isMesh) {
            object.castShadow = true; object.receiveShadow = true;
            if (object.morphTargetDictionary) selected.morphMeshes.push(object);
          }
          if (object.isBone) selected.bones[object.name] = object;
        });
        selected.modelRoot = root;
        selected.modelBasePosition.copy(root.position);
        selected.fallback.visible = false;
        selected.group.add(root);
        setModelStatus("Rigged GLB loaded · " + Object.keys(selected.bones).length + " bones · " + selected.morphMeshes.reduce((n,m)=>n+Object.keys(m.morphTargetDictionary||{}).length,0) + " morph targets");
      }, undefined, () => { if (!disposed) setModelStatus("GLB load failed · procedural stand-in retained"); });
    } else setModelStatus("Procedural stand-ins · select a rigged character in Character Lab");

    const resize = () => { const w = host.clientWidth, h = Math.max(300, host.clientHeight); camera.aspect = w / h; camera.updateProjectionMatrix(); renderer.setSize(w, h); };
    const observer = new ResizeObserver(resize); observer.observe(host);
    const animate = () => { raf = requestAnimationFrame(animate); controls.update(); renderer.render(scene, camera); };
    animate();
    host.__hifieldActors = actorGroups;
    return () => {
      disposed = true; cancelAnimationFrame(raf); observer.disconnect(); controls.dispose();
      scene.traverse(obj => {
        if (obj.geometry) obj.geometry.dispose();
        if (obj.material) (Array.isArray(obj.material) ? obj.material : [obj.material]).forEach(m => { Object.values(m).forEach(v => { if (v?.isTexture) v.dispose(); }); m.dispose(); });
      });
      renderer.dispose(); if (renderer.domElement.parentNode === host) host.removeChild(renderer.domElement);
      delete host.__hifieldActors;
    };
  }, [actorKey, characterAsset?.modelUrl, characterAsset?.characterName]);

  useEffect(() => {
    const host = mountRef.current, groups = host?.__hifieldActors || [];
    groups.forEach(({ group, actor, index, modelRoot, modelBasePosition, bones, morphMeshes }) => {
      const frames = actor.keyframes || [];
      let frame = frames[0] || {};
      for (const candidate of frames) { if (Number(candidate.time_seconds || 0) <= time) frame = candidate; else break; }
      const position = frame.stage_position || actor.initial_stage_position || { x: index ? 1.1 : -1.1, z: 0 };
      group.position.set(Number(position.x || 0), 0, Number(position.z || 0));
      const facing = Number(frame.facing_degrees ?? actor.facing_degrees ?? (index ? -90 : 90));
      group.rotation.y = THREE.MathUtils.degToRad(facing);
      group.userData.speaking = frame.dialogue_state === "speaking";
      group.children.forEach(child => { if (child.isMesh && child.geometry?.type === "TorusGeometry") child.material.color.set(frame.dialogue_state === "speaking" ? "#fff0a6" : (index % 2 ? "#9c91ff" : "#ff8b6b")); });
      const motionFrames = characterAsset?.retarget?.keyframes || [];
      if (modelRoot && motionFrames.length) {
        let motion = motionFrames[0];
        for (const candidate of motionFrames) { if (Number(candidate.time_seconds || 0) <= time) motion = candidate; else break; }
        const rootMove = motion.root_translation_y_up || [0,0,0];
        modelRoot.position.set(
          modelBasePosition.x + Number(rootMove[0] || 0),
          modelBasePosition.y + Number(rootMove[1] || 0),
          modelBasePosition.z + Number(rootMove[2] || 0)
        );
        const rootRot = motion.root_rotation_y_up || [0,0,0];
        modelRoot.rotation.set(Number(rootRot[0]||0), Number(rootRot[1]||0), Number(rootRot[2]||0));
        Object.entries(motion.bone_rotation_euler_y_up || {}).forEach(([boneName, angles]) => {
          const bone = bones[boneName];
          if (bone && Array.isArray(angles) && angles.length === 3) bone.rotation.set(Number(angles[0]), Number(angles[1]), Number(angles[2]));
        });
      }
      const faceFrames = facialAnimation?.keyframes || facialAnimation?.animation?.keyframes || [];
      if (faceFrames.length && morphMeshes.length) {
        let face = faceFrames[0];
        for (const candidate of faceFrames) { if (Number(candidate.time_seconds || 0) <= time) face = candidate; else break; }
        const channels = face.shape_keys || face.channels || face.blendshapes || {};
        const aliases = { jaw_open:["jawOpen","Jaw_Open","jaw_open","viseme_aa"], mouth_wide:["mouthWide","Mouth_Wide","mouth_wide","viseme_ih"], mouth_round:["mouthRound","Mouth_Round","mouth_round","viseme_ou"], mouth_closed:["mouthClosed","Mouth_Closed","mouth_closed","viseme_mbp"], smile:["Smile","smile"], frown:["Frown","frown"] };
        morphMeshes.forEach(mesh => Object.entries(mesh.morphTargetDictionary || {}).forEach(([name, index]) => {
          const key = Object.keys(aliases).find(k => aliases[k].includes(name)) || name;
          if (channels[key] !== undefined) mesh.morphTargetInfluences[index] = THREE.MathUtils.clamp(Number(channels[key]), 0, 1);
          else if (channels[name] !== undefined) mesh.morphTargetInfluences[index] = THREE.MathUtils.clamp(Number(channels[name]), 0, 1);
        }));
      }
    });
  }, [time, choreography, characterAsset?.retarget, facialAnimation]);

  return <div className="stage3d-shell">
    <div className="stage3d-canvas" ref={mountRef} />
    <div className="stage3d-hud"><span>LIVE DIGITAL ACTOR STAGE</span><span>{actors.length} ACTORS</span><span>ORBIT · PAN · ZOOM</span></div>
    <div className="stage3d-timeline"><label>SCENE TIME <b>{time.toFixed(1)}s</b></label><input aria-label="Scene preview time" type="range" min="0" max={duration} step="0.1" value={Math.min(time, duration)} onChange={e => setTime(Number(e.target.value))}/><button type="button" onClick={() => setTime(0)}>Reset</button></div>
    <div className="stage3d-legend">{actors.map((actor, i) => <span key={actor.character_name}><i className={i % 2 ? "violet" : "coral"}/>{actor.character_name}</span>)}</div>
    <div className="stage3d-diagnostics"><b>CHARACTER RUNTIME</b><span>{modelStatus}</span><span>{characterAsset?.retarget ? "Retarget track connected · "+characterAsset.retarget.frame_count+" frames" : "No retarget track connected"}</span><span>{facialAnimation ? "Facial animation data connected · controls apply only where GLB morph targets match" : "No facial animation track connected"}</span></div>
    <p className="story-note">Rigged GLB playback applies mapped bone rotations and root motion. Facial animation drives matching morph targets only; provider rigs without compatible face controls remain body-only. Review bone axes and deformation in Blender before final production.</p>
  </div>;
}

export default Stage3D;
