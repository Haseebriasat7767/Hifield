import React, { useEffect, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

function Stage3D({ choreography }) {
  const mountRef = useRef(null);
  const [time, setTime] = useState(0);
  const duration = Math.max(0.1, Number(choreography?.duration_seconds) || 5);
  const actors = choreography?.actors?.length ? choreography.actors : [
    { character_name: "Character A", initial_stage_position: { x: -1.1, z: 0 }, keyframes: [] },
    { character_name: "Character B", initial_stage_position: { x: 1.1, z: 0 }, keyframes: [] }
  ];

  useEffect(() => { setTime(0); }, [choreography]);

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
    host.appendChild(renderer.domElement);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.target.set(0, 0.8, 0);
    controls.enableDamping = true;
    controls.maxPolarAngle = Math.PI * 0.49;
    controls.minDistance = 3;
    controls.maxDistance = 22;

    scene.add(new THREE.HemisphereLight(0xc8ddff, 0x20202c, 2.1));
    const key = new THREE.DirectionalLight(0xffc1a8, 3.2);
    key.position.set(-4, 8, 5); key.castShadow = true; scene.add(key);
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
      const torso = new THREE.Mesh(new THREE.CapsuleGeometry(0.28, 0.62, 5, 10), material);
      torso.position.y = 1.12; torso.castShadow = true; group.add(torso);
      const head = new THREE.Mesh(new THREE.SphereGeometry(0.22, 18, 14), new THREE.MeshStandardMaterial({ color: "#e6c4ad", roughness: 0.8 }));
      head.position.y = 1.72; head.castShadow = true; group.add(head);
      for (const side of [-1, 1]) {
        const leg = new THREE.Mesh(new THREE.CapsuleGeometry(0.095, 0.58, 4, 8), dark);
        leg.position.set(side * 0.13, 0.43, 0); leg.castShadow = true; group.add(leg);
        const arm = new THREE.Mesh(new THREE.CapsuleGeometry(0.075, 0.48, 4, 8), material);
        arm.position.set(side * 0.37, 1.14, 0); arm.rotation.z = side * -0.12; arm.castShadow = true; group.add(arm);
      }
      const marker = new THREE.Mesh(new THREE.CircleGeometry(0.55, 32), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.14, side: THREE.DoubleSide }));
      marker.rotation.x = -Math.PI / 2; marker.position.y = 0.025; group.add(marker);
      const ring = new THREE.Mesh(new THREE.TorusGeometry(0.48, 0.018, 6, 40), new THREE.MeshBasicMaterial({ color }));
      ring.rotation.x = Math.PI / 2; ring.position.y = 0.04; group.add(ring);
      const labelCanvas = document.createElement("canvas"); labelCanvas.width = 512; labelCanvas.height = 96;
      const ctx = labelCanvas.getContext("2d"); ctx.fillStyle = "#f1f4fa"; ctx.font = "bold 34px sans-serif"; ctx.textAlign = "center"; ctx.fillText(actor.character_name || "Actor", 256, 58);
      const texture = new THREE.CanvasTexture(labelCanvas);
      const label = new THREE.Sprite(new THREE.SpriteMaterial({ map: texture, transparent: true, depthTest: false }));
      label.scale.set(2.4, 0.45, 1); label.position.y = 2.2; group.add(label);
      scene.add(group);
      return { group, actor, index };
    });

    let raf = 0;
    const resize = () => { const w = host.clientWidth, h = Math.max(300, host.clientHeight); camera.aspect = w / h; camera.updateProjectionMatrix(); renderer.setSize(w, h); };
    const observer = new ResizeObserver(resize); observer.observe(host);
    const animate = () => { raf = requestAnimationFrame(animate); controls.update(); renderer.render(scene, camera); };
    animate();

    host.__hifieldActors = actorGroups;
    host.__hifieldScene = scene;
    return () => {
      cancelAnimationFrame(raf); observer.disconnect(); controls.dispose();
      actorGroups.forEach(({ group }) => { group.traverse(obj => { if (obj.geometry) obj.geometry.dispose(); if (obj.material) { if (Array.isArray(obj.material)) obj.material.forEach(m => m.dispose()); else obj.material.dispose(); } }); });
      scene.traverse(obj => { if (obj.geometry) obj.geometry.dispose(); if (obj.material) { if (Array.isArray(obj.material)) obj.material.forEach(m => m.dispose()); else obj.material.dispose(); } });
      renderer.dispose(); if (renderer.domElement.parentNode === host) host.removeChild(renderer.domElement);
      delete host.__hifieldActors; delete host.__hifieldScene;
    };
  }, [actors.length, actors.map(a => a.character_name).join("|")]);

  useEffect(() => {
    const host = mountRef.current;
    const groups = host?.__hifieldActors || [];
    groups.forEach(({ group, actor, index }) => {
      const frames = actor.keyframes || [];
      let frame = frames[0] || {};
      for (const candidate of frames) { if (Number(candidate.time_seconds || 0) <= time) frame = candidate; else break; }
      const position = frame.stage_position || actor.initial_stage_position || { x: index ? 1.1 : -1.1, z: 0 };
      group.position.set(Number(position.x || 0), 0, Number(position.z || 0));
      const facing = Number(frame.facing_degrees ?? actor.facing_degrees ?? (index ? -90 : 90));
      group.rotation.y = THREE.MathUtils.degToRad(facing);
      group.userData.speaking = frame.dialogue_state === "speaking";
      group.children.forEach(child => { if (child.isMesh && child.geometry?.type === "TorusGeometry") child.material.color.set(frame.dialogue_state === "speaking" ? "#fff0a6" : (index % 2 ? "#9c91ff" : "#ff8b6b")); });
    });
  }, [time, choreography]);

  return <div className="stage3d-shell">
    <div className="stage3d-canvas" ref={mountRef} />
    <div className="stage3d-hud"><span>LIVE 3D BLOCKING PREVIEW</span><span>{actors.length} ACTORS</span><span>ORBIT · PAN · ZOOM</span></div>
    <div className="stage3d-timeline"><label>SCENE TIME <b>{time.toFixed(1)}s</b></label><input aria-label="Scene preview time" type="range" min="0" max={duration} step="0.1" value={Math.min(time, duration)} onChange={e => setTime(Number(e.target.value))}/><button type="button" onClick={() => setTime(0)}>Reset</button></div>
    <div className="stage3d-legend">{actors.map((actor, i) => <span key={actor.character_name}><i className={i % 2 ? "violet" : "coral"}/>{actor.character_name}</span>)}</div>
    <p className="story-note">Procedural stand-in actors are used until production-ready character meshes are connected. This is a navigable 3D blocking preview, not a photorealistic character renderer.</p>
  </div>;
}

export default Stage3D;
