import { consumeJobWakeups } from "./queue-consumer.js";
import { publishJobWakeup } from "./queue-producer.js";
const SUPABASE_URL = "https://zslnvvoknonuxavsbvsc.supabase.co";
const SUPABASE_ANON_KEY = "sb_publishable_8Ln4guJ2HPbezK2uT4bcpA_Fp4IehgI";
const TEXT_MODEL = "@cf/zai-org/glm-4.7-flash";
const IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell";
const SPEECH_MODEL = "@cf/deepgram/aura-2-en";
const VIDEO_MODEL = "alibaba/happywan";
const VIDEO_IMAGE_MODEL = "alibaba/hh1.1-i2v";
const ALLOWED_ORIGINS = new Set(["https://hifield.pages.dev", "http://localhost:5173"]);
function cors(origin) { return {"Access-Control-Allow-Origin": ALLOWED_ORIGINS.has(origin) ? origin : "https://hifield.pages.dev","Access-Control-Allow-Methods":"GET,POST,OPTIONS","Access-Control-Allow-Headers":"Authorization,Content-Type","Access-Control-Max-Age":"86400","Vary":"Origin"}; }
function json(data,status,origin) { if(data && data.error && !data.detail) data={...data,detail:data.error}; return new Response(JSON.stringify(data),{status,headers:{...cors(origin),"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store"}}); }
async function authenticate(request) {
 const auth=request.headers.get("Authorization")||"";
 if(!auth.startsWith("Bearer ")) return null;
 const response=await fetch(SUPABASE_URL+"/auth/v1/user",{headers:{apikey:SUPABASE_ANON_KEY,Authorization:auth}});
 if(!response.ok) return null; const user=await response.json(); return user&&user.id?user:null;
}
function parseJson(raw) {
 if(typeof raw!=="string") return null;
 const s=raw.trim().replace(/^```(?:json)?s*/i,"").replace(/s*```$/,"");
 try{return JSON.parse(s)}catch{}
 const a=s.indexOf("{"),b=s.lastIndexOf("}");
 if(a>=0&&b>a){try{return JSON.parse(s.slice(a,b+1))}catch{}}
 return null;
}
async function generateJson(env,user,system,prompt,maxTokens=3500) {
 const result=await env.AI.run(TEXT_MODEL,{messages:[{role:"system",content:system},{role:"user",content:prompt}],max_completion_tokens:Math.min(Math.max(maxTokens,256),5000),temperature:0.7,response_format:{type:"json_object"},chat_template_kwargs:{enable_thinking:false,clear_thinking:true},user:user.id});
 const raw=result?.response??result?.choices?.[0]?.message?.content??result?.result?.response;
 const parsed=raw&&typeof raw==="object"?raw:parseJson(raw);
 if(!parsed) throw new Error("AI model did not return valid JSON. Retry with a shorter brief.");
 return parsed;
}
export default { async fetch(request,env) {
 const origin=request.headers.get("Origin")||"",url=new URL(request.url);
 if(request.method==="OPTIONS") return new Response(null,{status:204,headers:cors(origin)});
 if(request.method==="GET"&&url.pathname==="/health") return json({status:"ok",provider:"cloudflare-workers-ai",capabilities:{text:true,image:true,speech:true,video:true,video_generation_enabled:env.HIFIELD_VIDEO_ENABLED==="true",permanent_media_storage:true},models:{text:TEXT_MODEL,image:IMAGE_MODEL,speech:SPEECH_MODEL,video:VIDEO_MODEL,video_image:VIDEO_IMAGE_MODEL},video_status:env.HIFIELD_VIDEO_ENABLED==="true"?"enabled_with_provider_billing_guard":"integrated_but_disabled_to_prevent_unapproved_provider_charges"},200,origin);
 if(request.method!=="POST") return json({error:"Method not allowed"},405,origin);
 if(url.pathname==="/internal/queue/wakeup") {
  if(Number(request.headers.get("Content-Length")||0)>8000) return json({error:"Queue wakeup too large."},413,origin);
  const result=await publishJobWakeup(request,env);
  return json(result.body,result.status,origin);
 }
 const user=await authenticate(request); if(!user) return json({error:"Sign in to Hifield to use AI generation."},401,origin);
 let body; try { if(Number(request.headers.get("Content-Length")||0)>45000) return json({error:"Request too large."},413,origin); body=await request.json(); } catch { return json({error:"Invalid JSON request."},400,origin); }
 try {
  if(url.pathname==="/v1/story/package") {
   const premise=String(body.premise||"").trim(); if(premise.length<10||premise.length>5000) return json({error:"Story premise must be between 10 and 5,000 characters."},400,origin);
   const content=await generateJson(env,user,"You are Hifield, a professional feature-film screenwriter and story architect. Return only valid JSON. Create original, coherent, filmable material. Never claim assets have been generated.","Create a complete story package. Return JSON with keys: working_title, genre, format, logline, synopsis, themes (array), tone, world, characters (array of objects with name, role, age_range, personality, goal, flaw, arc, visual_identity, voice_profile), act_structure (array of objects with act, purpose, beats), scene_outline (array of objects with scene_number, location, time, action, characters, dramatic_purpose), screenplay_sample (string), continuity_rules (array).\nBrief: "+JSON.stringify(body).slice(0,9000),4200);
   return json({provider:"cloudflare-workers-ai",model:TEXT_MODEL,generation_type:"story_package",content},200,origin);
  }
  if(url.pathname==="/v1/studio/run") {
   const task=String(body.task||"creative_development").slice(0,80),brief=JSON.stringify(body.brief||{}).slice(0,5000),context=JSON.stringify(body.context||{}).slice(0,9000);
   const content=await generateJson(env,user,"You are Hifield's specialist film-production assistant. Return only valid JSON matching the requested task. Be specific, original, internally consistent, and production-ready. Do not claim images, video, audio, or files were created unless the task actually created them.","Task: "+task+"\nBrief: "+brief+"\nContext: "+context+"\nReturn a useful JSON object. For character_bible include characters array. For world_bible include world, locations, cultures, rules, motifs. For scene_breakdown include scenes array. For shot_design include shots array.",3600);
   return json({provider:"cloudflare-workers-ai",model:TEXT_MODEL,generation_type:task,content},200,origin);
  }
  if(url.pathname==="/v1/media/images") {
   const prompt=String(body.prompt||"").trim(); if(prompt.length<8||prompt.length>2048) return json({error:"Image prompt must be between 8 and 2,048 characters."},400,origin);
   const result=await env.AI.run(IMAGE_MODEL,{prompt,steps:4}); if(!result?.image) throw new Error("Image model returned no image.");
   const dataUri="data:image/jpeg;base64,"+result.image;
   return json({id:crypto.randomUUID(),url:dataUri,data_uri:dataUri,provider:"cloudflare-workers-ai",model:IMAGE_MODEL,format:"jpeg"},200,origin);
  }
  if(url.pathname==="/v1/media/speech") {
   const text=String(body.text||"").trim(); if(!text||text.length>5000) return json({error:"Speech text must contain 1 to 5,000 characters."},400,origin);
   const map={coral:"luna",alloy:"apollo",echo:"orion",fable:"andromeda",onyx:"atlas",nova:"athena",shimmer:"aurora"};
   const speaker=map[String(body.voice||"").toLowerCase()]||"luna";
   const audio=await env.AI.run(SPEECH_MODEL,{text,speaker,encoding:"mp3"});
   return new Response(audio,{status:200,headers:{...cors(origin),"Content-Type":"audio/mpeg","Cache-Control":"no-store","X-Hifield-Provider":"cloudflare-workers-ai","X-Hifield-Model":SPEECH_MODEL}});
  }
  if(url.pathname==="/v1/media/videos") {
   if(env.HIFIELD_VIDEO_ENABLED!=="true") return json({error:"Video generation is integrated but currently disabled to protect your $0 budget. The available Cloudflare AI Gateway video models are third-party inference and may incur charges. Enable only after reviewing and approving provider pricing."},503,origin);
   if(body.confirm_provider_costs!==true) return json({error:"Explicit confirmation of possible third-party video inference charges is required."},402,origin);
   const projectId=String(body.project_id||"").trim();
   const prompt=String(body.prompt||"").trim();
   const duration=Math.min(15,Math.max(3,Number(body.duration_seconds)||5));
   const ratio=["16:9","9:16","1:1","4:3","3:4"].includes(body.aspect_ratio)?body.aspect_ratio:"16:9";
   if(!projectId) return json({error:"Select a saved project so the generated clip can be stored privately."},400,origin);
   if(prompt.length<8||prompt.length>2500) return json({error:"Video prompt must contain 8 to 2,500 characters."},400,origin);
   const projectCheck=await fetch(SUPABASE_URL+"/rest/v1/projects?select=project_id&project_id=eq."+encodeURIComponent(projectId)+"&owner_id=eq."+encodeURIComponent(user.id),{headers:{apikey:SUPABASE_ANON_KEY,Authorization:request.headers.get("Authorization")}});
   if(!projectCheck.ok) throw new Error("Could not validate project ownership before video generation.");
   const ownedProjects=await projectCheck.json();
   if(!Array.isArray(ownedProjects)||!ownedProjects.length) return json({error:"Project not found or not owned by this account."},404,origin);
   const imageUrl=typeof body.image_url==="string"&&body.image_url.startsWith("https://")?body.image_url:null;
   const model=imageUrl?VIDEO_IMAGE_MODEL:VIDEO_MODEL;
   const input=imageUrl?{image:imageUrl,prompt,resolution:"720P",duration}:{prompt,resolution:"720P",ratio,duration};
   const generated=await env.AI.run(model,input,{gateway:{id:"default"}});
   const videoUrl=generated?.result?.video||generated?.video||generated?.task?.content?.url;
   if(!videoUrl||typeof videoUrl!=="string") throw new Error("Video provider returned no completed video URL.");
   const videoResponse=await fetch(videoUrl);
   if(!videoResponse.ok) throw new Error("Could not retrieve the generated video from the provider.");
   const videoType=(videoResponse.headers.get("Content-Type")||"video/mp4").split(";")[0];
   if(!videoType.startsWith("video/")) throw new Error("Provider output was not a video file.");
   const bytes=await videoResponse.arrayBuffer();
   if(bytes.byteLength<1||bytes.byteLength>50*1024*1024) throw new Error("Generated video exceeds the current 50 MB private-storage limit.");
   const assetId=crypto.randomUUID();
   const safeProject=projectId.replace(/[^a-zA-Z0-9_-]/g,"");
   if(safeProject!==projectId) return json({error:"Invalid project identifier."},400,origin);
   const path=user.id+"/"+projectId+"/"+assetId+"/generated-video.mp4";
   const storageUrl=SUPABASE_URL+"/storage/v1/object/hifield-assets/"+path.split("/").map(encodeURIComponent).join("/");
   const upload=await fetch(storageUrl,{method:"POST",headers:{apikey:SUPABASE_ANON_KEY,Authorization:request.headers.get("Authorization"),"Content-Type":videoType,"x-upsert":"false"},body:bytes});
   if(!upload.ok) throw new Error("Video was generated but private storage upload failed ("+upload.status+").");
   const row={asset_id:assetId,project_id:projectId,owner_id:user.id,asset_type:"video",name:"Generated video clip",media_url:path,metadata:{storage_bucket:"hifield-assets",storage_path:path,content_type:videoType,size_bytes:bytes.byteLength,provider:"cloudflare-ai-gateway",model,storage:"supabase-private"},created_at:Date.now()/1000};
   const saved=await fetch(SUPABASE_URL+"/rest/v1/project_assets",{method:"POST",headers:{apikey:SUPABASE_ANON_KEY,Authorization:request.headers.get("Authorization"),"Content-Type":"application/json",Prefer:"return=representation"},body:JSON.stringify(row)});
   if(!saved.ok){await fetch(storageUrl,{method:"DELETE",headers:{apikey:SUPABASE_ANON_KEY,Authorization:request.headers.get("Authorization")}});throw new Error("Generated video was uploaded but its project record could not be saved; storage object rolled back.");}
   const signed=await fetch(SUPABASE_URL+"/storage/v1/object/sign/hifield-assets/"+path.split("/").map(encodeURIComponent).join("/"),{method:"POST",headers:{apikey:SUPABASE_ANON_KEY,Authorization:request.headers.get("Authorization"),"Content-Type":"application/json"},body:JSON.stringify({expiresIn:3600})});
   const signedData=signed.ok?await signed.json():{};
   const signedUrl=signedData.signedURL?new URL(signedData.signedURL,SUPABASE_URL).toString():null;
   return json({job_id:assetId,asset_id:assetId,status:"succeeded",video_url:signedUrl,prompt,provider:"cloudflare-ai-gateway",model,storage_path:path,storage:"supabase-private",duration_seconds:duration},200,origin);
  }
  return json({error:"Route not found."},404,origin);
 } catch(error) { return json({error:String(error?.message||"AI generation failed").slice(0,500)},502,origin); }
}, async queue(batch, env) {
 await consumeJobWakeups(batch, env);
}};
