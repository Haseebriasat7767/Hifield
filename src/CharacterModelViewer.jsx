import React,{useEffect,useRef,useState} from "react";
import * as THREE from "three";
import {GLTFLoader} from "three/examples/jsm/loaders/GLTFLoader.js";
import {OrbitControls} from "three/examples/jsm/controls/OrbitControls.js";

export default function CharacterModelViewer({modelUrl,label="Character preview",facialPreview}){
  const host=useRef(null);
  const [status,setStatus]=useState("Loading 3D viewer...");
  const [hasAnimation,setHasAnimation]=useState(false);
  const [playing,setPlaying]=useState(true);
  const playingRef=useRef(true);
  const facialPreviewRef=useRef(facialPreview);
  useEffect(()=>{facialPreviewRef.current=facialPreview;},[facialPreview]);
  useEffect(()=>{playingRef.current=playing;},[playing]);
  useEffect(()=>{
    if(!host.current)return;
    const element=host.current;
    const scene=new THREE.Scene();
    scene.background=new THREE.Color("#101116");
    const camera=new THREE.PerspectiveCamera(36,1,0.01,1000);
    camera.position.set(3.2,2.1,4.2);
    const renderer=new THREE.WebGLRenderer({antialias:true,alpha:false});
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
    renderer.outputColorSpace=THREE.SRGBColorSpace;
    renderer.toneMapping=THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure=1.1;
    element.appendChild(renderer.domElement);
    const controls=new OrbitControls(camera,renderer.domElement);
    controls.enableDamping=true;
    controls.target.set(0,1,0);
    controls.minDistance=1;
    controls.maxDistance=12;
    scene.add(new THREE.HemisphereLight(0xdce8ff,0x34313b,2.0));
    const key=new THREE.DirectionalLight(0xffe2c4,3.0);key.position.set(4,7,5);scene.add(key);
    const fill=new THREE.DirectionalLight(0x8caeff,1.2);fill.position.set(-5,3,-4);scene.add(fill);
    const grid=new THREE.GridHelper(8,32,0x474955,0x292b34);grid.position.y=0;scene.add(grid);
    const clock=new THREE.Clock();
    let mixer=null,root=null,frame=0,disposed=false;
    const resize=()=>{
      const w=Math.max(1,element.clientWidth),h=Math.max(1,element.clientHeight);
      camera.aspect=w/h;camera.updateProjectionMatrix();renderer.setSize(w,h,false);
    };
    const observer=new ResizeObserver(resize);observer.observe(element);resize();
    if(!modelUrl){setStatus("Generate a character model to preview it here.");}
    else{
      setStatus("Loading character GLB...");
      new GLTFLoader().load(modelUrl,(gltf)=>{
        if(disposed)return;
        root=gltf.scene;
        const bounds=new THREE.Box3().setFromObject(root);
        const size=bounds.getSize(new THREE.Vector3());
        const center=bounds.getCenter(new THREE.Vector3());
        root.position.sub(center);
        const scale=1.9/Math.max(size.y,0.001);
        root.scale.setScalar(scale);
        root.position.y=-(bounds.min.y-center.y)*scale;
        scene.add(root);
        controls.target.set(0,0.9,0);
        if(gltf.animations?.length){
          mixer=new THREE.AnimationMixer(root);
          mixer.clipAction(gltf.animations[0]).reset().play();
          setHasAnimation(true);
        }else setHasAnimation(false);
        setStatus(gltf.animations?.length ? "Loaded · "+gltf.animations.length+" animation clip(s)" : "Loaded · static pose");
      },undefined,(err)=>{if(!disposed)setStatus("Could not load this GLB. Check that the media URL is reachable.");});
    }
    const animate=()=>{
      if(disposed)return;
      frame=requestAnimationFrame(animate);
      const delta=Math.min(clock.getDelta(),0.05);
      if(mixer&&playingRef.current)mixer.update(delta);
      if(root){
        const channels=facialPreviewRef.current?.channels||{};
        const aliases={jaw_open:["jawOpen","Jaw_Open","jaw_open"],mouth_wide:["mouthWide","Mouth_Wide","mouth_wide"],mouth_round:["mouthRound","Mouth_Round","mouth_round"],mouth_closed:["mouthClosed","Mouth_Closed","mouth_closed"],smile:["Smile","smile","mouthSmileLeft","mouthSmileRight"],frown:["Frown","frown","mouthFrownLeft","mouthFrownRight"],brow_raise:["Brow_Raise","brow_raise","browInnerUp"],brow_furrow:["Brow_Furrow","brow_furrow","browDownLeft","browDownRight"],cheek_raise:["Cheek_Raise","cheek_raise","cheekSquintLeft","cheekSquintRight"],eye_squint:["Eye_Squint","eye_squint","eyeSquintLeft","eyeSquintRight"],eye_wide:["Eye_Wide","eye_wide","eyeWideLeft","eyeWideRight"],lip_press:["mouthPress","Mouth_Press","lip_press"],jaw_tension:["Jaw_Tension","jaw_tension"]};
        root.traverse(object=>{
          if(!object.isMesh||!object.morphTargetDictionary||!object.morphTargetInfluences)return;
          Object.entries(object.morphTargetDictionary).forEach(([name,index])=>{
            const channel=Object.keys(aliases).find(key=>aliases[key].includes(name));
            if(channel&&channels[channel]!==undefined)object.morphTargetInfluences[index]=THREE.MathUtils.clamp(Number(channels[channel]),0,1);
          });
        });
      }
      controls.update();
      renderer.render(scene,camera);
    };
    animate();
    return ()=>{
      disposed=true;cancelAnimationFrame(frame);observer.disconnect();controls.dispose();
      if(root)root.traverse(obj=>{if(obj.geometry)obj.geometry.dispose();if(obj.material){const mats=Array.isArray(obj.material)?obj.material:[obj.material];mats.forEach(m=>{for(const value of Object.values(m)){if(value?.isTexture)value.dispose();}m.dispose();});}});
      renderer.dispose();if(renderer.domElement.parentNode===element)element.removeChild(renderer.domElement);
    };
  },[modelUrl]);
  return <div className="character-model-viewer">
    <div className="character-viewer-head"><span>{label}</span>{hasAnimation&&<button type="button" onClick={()=>setPlaying(v=>!v)}>{playing?"Pause motion":"Play motion"}</button>}</div>
    <div className="character-viewer-canvas" ref={host}/>
    <div className="character-viewer-status">{status} · Drag to orbit · Scroll to zoom</div>
  </div>;
}
