import "jsr:@supabase/functions-js/edge-runtime.d.ts";
import { createClient } from "npm:@supabase/supabase-js@2";

const url = Deno.env.get("SUPABASE_URL") ?? "";
const key = Deno.env.get("SUPABASE_ANON_KEY") ?? "";
const origins = ["https://hifield.pages.dev", "http://localhost:5173"];

function json(body: unknown, status = 200, origin = "") {
  const h = new Headers({"content-type":"application/json","cache-control":"no-store","vary":"Origin"});
  if (origins.includes(origin)) {
    h.set("access-control-allow-origin", origin);
    h.set("access-control-allow-headers", "authorization, apikey, content-type");
    h.set("access-control-allow-methods", "GET, POST, PATCH, PUT, DELETE, OPTIONS");
  }
  return new Response(status === 204 ? null : JSON.stringify(body), {status, headers:h});
}

Deno.serve(async (req: Request) => {
  const origin = req.headers.get("origin") ?? "";
  if (req.method === "OPTIONS") return json({}, 204, origin);
  if (!url || !key) return json({error:"API configuration missing"},503,origin);
  const parts = new URL(req.url).pathname.split("/").filter(Boolean);
  const functionIndex = parts.lastIndexOf("hifield-api");
  if (functionIndex >= 0) parts.splice(0, functionIndex + 1);
  if (parts[0] === "api" && parts[1] === "v1") parts.splice(0, 2);
  if (parts.length === 1 && parts[0] === "health" && req.method === "GET") {
    return json({service:"hifield-api",status:"ok",mode:"free-edge-api",auth:"supabase"},200,origin);
  }
  const auth = req.headers.get("authorization") ?? "";
  const match = auth.match(/^Bearer (.+)$/i);
  if (!match) return json({error:"Supabase sign-in required"},401,origin);
  const client = createClient(url,key,{global:{headers:{Authorization:auth}},auth:{persistSession:false,autoRefreshToken:false}});
  const result = await client.auth.getUser(match[1]);
  if (result.error || !result.data.user) return json({error:"Invalid session"},401,origin);
  const owner = result.data.user.id;

  if (parts[0] !== "projects" || parts.length < 1 || parts.length > 4) return json({error:"Not found"},404,origin);
  if (parts.length === 1 && req.method === "GET") {
    const q = await client.from("projects").select("*").eq("owner_id",owner).order("updated_at",{ascending:false});
    if (q.error) return json({error:"Could not list projects"},500,origin);
    return json({projects:q.data ?? []},200,origin);
  }
  if (parts.length === 1 && req.method === "POST") {
    let b: Record<string,unknown>;
    try { b = await req.json(); } catch { return json({error:"Invalid JSON"},400,origin); }
    const title = typeof b.title === "string" ? b.title.trim().slice(0,160) : "";
    if (!title) return json({error:"Project title required"},400,origin);
    const now = Date.now()/1000;
    const q = await client.from("projects").insert({
      project_id:crypto.randomUUID(), owner_id:owner, title,
      description:typeof b.description === "string" ? b.description.slice(0,4000) : "",
      genre:typeof b.genre === "string" ? b.genre.slice(0,80) : "Drama",
      format:typeof b.format === "string" ? b.format.slice(0,80) : "Feature film",
      status:"development", data:{workspace:{},...(b.data && typeof b.data === "object" ? b.data as Record<string,unknown> : {})},
      created_at:now, updated_at:now
    }).select().single();
    if (q.error) return json({error:"Could not create project"},500,origin);
    return json({project:q.data,project_id:q.data.project_id},201,origin);
  }

  const projectId = parts[1];
  if (!projectId) return json({error:"Project ID required"},400,origin);
  const project = await client.from("projects").select("project_id,owner_id,data").eq("project_id",projectId).eq("owner_id",owner).maybeSingle();
  if (project.error) return json({error:"Could not load project"},500,origin);
  if (!project.data) return json({error:"Project not found"},404,origin);

  if (parts.length === 2 && req.method === "GET") {
    const q = await client.from("projects").select("*").eq("project_id",projectId).eq("owner_id",owner).maybeSingle();
    return q.error ? json({error:"Could not load project"},500,origin) : json({project:q.data},200,origin);
  }
  if (parts.length === 2 && req.method === "PATCH") {
    let b: Record<string,unknown>;
    try { b = await req.json(); } catch { return json({error:"Invalid JSON"},400,origin); }
    const patch: Record<string,unknown> = {updated_at:Date.now()/1000};
    for (const k of ["title","description","genre","format","status","data"]) if (k in b) patch[k]=b[k];
    const q = await client.from("projects").update(patch).eq("project_id",projectId).eq("owner_id",owner).select().maybeSingle();
    return q.error ? json({error:"Could not update project"},500,origin) : q.data ? json({project:q.data},200,origin) : json({error:"Project not found"},404,origin);
  }
  if (parts.length === 2 && req.method === "DELETE") {
    // Remove private Storage objects before deleting the project row. Otherwise the
    // database cascade can erase asset metadata while leaving inaccessible files behind.
    const assetRows = await client.from("project_assets").select("media_url")
      .eq("project_id",projectId).eq("owner_id",owner);
    if (assetRows.error) return json({error:"Could not prepare project media cleanup; project was not deleted"},500,origin);
    const ownedPaths = (assetRows.data ?? [])
      .map(asset => typeof asset.media_url === "string" ? asset.media_url : "")
      .filter(path => path.startsWith(owner+"/"+projectId+"/"));
    if (ownedPaths.length) {
      const removed = await client.storage.from("hifield-assets").remove(ownedPaths);
      if (removed.error) return json({error:"Could not remove private project media; project was not deleted"},500,origin);
    }
    const q = await client.from("projects").delete().eq("project_id",projectId).eq("owner_id",owner).select("project_id").maybeSingle();
    return q.error ? json({error:"Project media was cleaned but the project record could not be deleted"},500,origin) : q.data ? json({deleted:true,project_id:q.data.project_id,media_objects_removed:ownedPaths.length},200,origin) : json({error:"Project not found"},404,origin);
  }

  if (parts.length === 3 && parts[2] === "workspace" && req.method === "GET") {
    const data = project.data.data && typeof project.data.data === "object" ? project.data.data as Record<string,unknown> : {};
    return json({workspace:data.workspace && typeof data.workspace === "object" ? data.workspace : {}},200,origin);
  }
  if (parts.length === 3 && parts[2] === "workspace" && req.method === "PUT") {
    let workspace: Record<string,unknown>;
    try { workspace = await req.json(); } catch { return json({error:"Invalid JSON"},400,origin); }
    const oldData = project.data.data && typeof project.data.data === "object" ? project.data.data as Record<string,unknown> : {};
    const q = await client.from("projects").update({data:{...oldData,workspace},updated_at:Date.now()/1000}).eq("project_id",projectId).eq("owner_id",owner).select("project_id").maybeSingle();
    return q.error ? json({error:"Could not save workspace"},500,origin) : json({saved:true,project_id:projectId},200,origin);
  }

  if (parts.length === 3 && parts[2] === "continuity" && req.method === "GET") {
    const q = await client.from("continuity_facts").select("*").eq("project_id",projectId).eq("owner_id",owner).order("created_at",{ascending:true});
    return q.error ? json({error:"Could not load continuity facts"},500,origin) : json(q.data ?? [],200,origin);
  }
  if (parts.length === 3 && parts[2] === "continuity" && req.method === "POST") {
    let b: Record<string,unknown>;
    try { b = await req.json(); } catch { return json({error:"Invalid JSON"},400,origin); }
    const name = typeof b.name === "string" ? b.name.trim().slice(0,160) : "";
    const description = typeof b.canonical_description === "string" ? b.canonical_description.trim().slice(0,4000) : "";
    if (!name || !description) return json({error:"Name and canonical description required"},400,origin);
    const now=Date.now()/1000;
    const q=await client.from("continuity_facts").insert({fact_id:crypto.randomUUID(),project_id:projectId,owner_id:owner,entity_type:typeof b.entity_type==="string"?b.entity_type.slice(0,40):"character",name,canonical_description:description,attributes:b.attributes&&typeof b.attributes==="object"?b.attributes:{},status:"canon",source:"manual",created_at:now,updated_at:now}).select().single();
    return q.error ? json({error:"Could not create continuity fact"},500,origin) : json(q.data,201,origin);
  }
  if (parts.length === 4 && parts[2] === "continuity" && parts[3] === "context" && req.method === "GET") {
    const q=await client.from("continuity_facts").select("*").eq("project_id",projectId).eq("owner_id",owner).eq("status","canon").order("created_at",{ascending:true});
    return q.error ? json({error:"Could not load continuity context"},500,origin) : json({canonical_facts:q.data ?? []},200,origin);
  }
  if (parts.length === 4 && parts[2] === "continuity" && ["PATCH","DELETE"].includes(req.method)) {
    const factId=parts[3];
    if (req.method === "DELETE") {
      const q=await client.from("continuity_facts").delete().eq("fact_id",factId).eq("project_id",projectId).eq("owner_id",owner).select("fact_id").maybeSingle();
      return q.error ? json({error:"Could not delete continuity fact"},500,origin) : q.data ? json({deleted:true},200,origin) : json({error:"Continuity fact not found"},404,origin);
    }
    let b: Record<string,unknown>;
    try { b=await req.json(); } catch { return json({error:"Invalid JSON"},400,origin); }
    const patch:Record<string,unknown>={updated_at:Date.now()/1000};
    for(const k of ["entity_type","name","canonical_description","attributes","status"]) if(k in b) patch[k]=b[k];
    const q=await client.from("continuity_facts").update(patch).eq("fact_id",factId).eq("project_id",projectId).eq("owner_id",owner).select().maybeSingle();
    return q.error ? json({error:"Could not update continuity fact"},500,origin) : q.data ? json(q.data,200,origin) : json({error:"Continuity fact not found"},404,origin);
  }

  if (parts.length === 3 && parts[2] === "assets" && req.method === "GET") {
    const q=await client.from("project_assets").select("*").eq("project_id",projectId).eq("owner_id",owner).order("created_at",{ascending:false});
    if(q.error) return json({error:"Could not load project assets"},500,origin);
    const assets=await Promise.all((q.data ?? []).map(async asset=>{
      if(!asset.media_url || !String(asset.media_url).startsWith(owner+"/")) return asset;
      const signed=await client.storage.from("hifield-assets").createSignedUrl(asset.media_url,3600);
      return {...asset,signed_url:signed.data?.signedUrl ?? null};
    }));
    return json(assets,200,origin);
  }
  if (parts.length === 4 && parts[2] === "assets" && parts[3] === "upload" && req.method === "POST") {
    let form:FormData;
    try { form=await req.formData(); } catch { return json({error:"Expected multipart form data"},400,origin); }
    const file=form.get("file");
    if(!(file instanceof File)) return json({error:"Choose a file to upload"},400,origin);
    const maxBytes=50*1024*1024;
    if(file.size<1 || file.size>maxBytes) return json({error:"Uploads are limited to 50 MB on the current free storage configuration"},413,origin);
    const allowed=new Set(["video/mp4","video/webm","image/jpeg","image/png","image/webp","audio/mpeg","audio/wav","audio/x-wav","audio/mp4","audio/ogg","application/json"]);
    if(!allowed.has(file.type)) return json({error:"Unsupported media type"},415,origin);
    const rawName=String(form.get("name")||file.name||"asset").trim().slice(0,200);
    const safeName=(file.name||"asset").replace(/[^a-zA-Z0-9._-]/g,"_").slice(0,160) || "asset";
    const assetId=crypto.randomUUID();
    const storagePath=owner+"/"+projectId+"/"+assetId+"/"+safeName;
    const upload=await client.storage.from("hifield-assets").upload(storagePath,file,{contentType:file.type,upsert:false});
    if(upload.error) return json({error:"Private media upload failed: "+upload.error.message},upload.error.message.toLowerCase().includes("size")?413:500,origin);
    const assetType=String(form.get("asset_type")||"other").slice(0,60);
    const inserted=await client.from("project_assets").insert({
      asset_id:assetId,project_id:projectId,owner_id:owner,asset_type:assetType,name:rawName,
      media_url:storagePath,metadata:{storage_bucket:"hifield-assets",storage_path:storagePath,original_filename:file.name,content_type:file.type,size_bytes:file.size,storage:"supabase-private",malware_scan_status:"not_scanned"}
    }).select().single();
    if(inserted.error) {
      await client.storage.from("hifield-assets").remove([storagePath]);
      return json({error:"File was uploaded but its project record could not be saved; the object was rolled back."},500,origin);
    }
    const signed=await client.storage.from("hifield-assets").createSignedUrl(storagePath,3600);
    return json({...inserted.data,signed_url:signed.data?.signedUrl??null},201,origin);
  }
  if (parts.length === 3 && parts[2] === "assets" && req.method === "POST") {
    let b:Record<string,unknown>;
    try { b=await req.json(); } catch { return json({error:"Invalid JSON"},400,origin); }
    const name=typeof b.name==="string"?b.name.trim().slice(0,200):"";
    const assetType=typeof b.asset_type==="string"?b.asset_type.slice(0,60):"reference";
    const mediaUrl=typeof b.media_url==="string"?b.media_url.slice(0,2000):"";
    if(!name) return json({error:"Asset name required"},400,origin);
    if(mediaUrl && !/^https:\/\//i.test(mediaUrl) && !mediaUrl.startsWith(owner+"/"+projectId+"/")) return json({error:"Storage path must belong to this account and project"},403,origin);
    const q=await client.from("project_assets").insert({asset_id:crypto.randomUUID(),project_id:projectId,owner_id:owner,asset_type:assetType,name,media_url:mediaUrl,metadata:{...(b.metadata&&typeof b.metadata==="object"?b.metadata:{}),malware_scan_status:"not_scanned"},created_at:Date.now()/1000}).select().single();
    return q.error?json({error:"Could not save project asset"},500,origin):json(q.data,201,origin);
  }
  if (parts.length === 4 && parts[2] === "assets" && req.method === "DELETE") {
    const existing=await client.from("project_assets").select("asset_id,media_url").eq("asset_id",parts[3]).eq("project_id",projectId).eq("owner_id",owner).maybeSingle();
    if(existing.error) return json({error:"Could not load project asset"},500,origin);
    if(!existing.data) return json({error:"Asset not found"},404,origin);
    if(existing.data.media_url && String(existing.data.media_url).startsWith(owner+"/")) {
      const removed=await client.storage.from("hifield-assets").remove([existing.data.media_url]);
      if(removed.error) return json({error:"Could not remove private media object"},500,origin);
    }
    const q=await client.from("project_assets").delete().eq("asset_id",parts[3]).eq("project_id",projectId).eq("owner_id",owner).select("asset_id").maybeSingle();
    return q.error?json({error:"Could not delete project asset"},500,origin):q.data?json({deleted:true},200,origin):json({error:"Asset not found"},404,origin);
  }
  return json({error:"Not found"},404,origin);
});
