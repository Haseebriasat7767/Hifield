import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, FileAudio, FileImage, FileText, FileVideo, FolderOpen, RefreshCw, ShieldCheck, UploadCloud, Trash2 } from "lucide-react";
import "./ProjectAssetLibrary.css";
import { supabase } from "./supabaseClient.js";

const ACCEPTED = "video/mp4,video/webm,image/jpeg,image/png,image/webp,audio/mpeg,audio/wav,audio/x-wav,audio/mp4,audio/ogg,application/json";
const MAX_BYTES = 50 * 1024 * 1024;
const TYPES = ["video","image","audio","document","storyboard","character","world","scene","shot","other"];

function explainUploadError(status, detail) {
  if (status === 503 && /storage/i.test(detail || "")) return detail;
  if (status === 503) return detail || "Private storage is not configured yet.";
  if (status === 413) return "This file exceeds the current 50 MB free-storage upload limit.";
  if (status === 415) return detail || "This file format is not supported or its file signature did not match.";
  if (status === 401 || status === 403) return "Your session is not authorized. Sign in again, then retry.";
  return detail || "Upload failed. Please retry.";
}

function AssetIcon({ type }) {
  if (type === "video") return <FileVideo size={18}/>;
  if (type === "image" || type === "storyboard") return <FileImage size={18}/>;
  if (type === "audio") return <FileAudio size={18}/>;
  return <FileText size={18}/>;
}

export default function ProjectAssetLibrary({ apiBase, projectId, projectTitle }) {
  const inputRef = useRef(null);
  const [assets, setAssets] = useState([]);
  const [assetType, setAssetType] = useState("video");
  const [selectedFile, setSelectedFile] = useState(null);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [deletingId, setDeletingId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const endpoint = useMemo(() => apiBase + "/api/v1/projects/" + encodeURIComponent(projectId || "") + "/assets", [apiBase, projectId]);

  const apiRequest = useCallback(async (options = {}) => {
    const { data: { session } } = await supabase.auth.getSession();
    const headers = new Headers(options.headers || {});
    if (supabase.supabaseKey) headers.set("apikey", supabase.supabaseKey);
    if (session?.access_token) headers.set("Authorization", "Bearer " + session.access_token);
    return fetch(endpoint + (options.path || ""), { ...options, path: undefined, headers });
  }, [endpoint]);

  const refresh = useCallback(async () => {
    if (!projectId) { setAssets([]); return; }
    setLoading(true); setError("");
    try {
      const response = await apiRequest({ headers: { Accept: "application/json" } });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(explainUploadError(response.status, payload.detail));
      setAssets(Array.isArray(payload) ? payload : []);
    } catch (err) { setError(err.message || "Could not load project assets."); }
    finally { setLoading(false); }
  }, [apiRequest, projectId]);

  useEffect(() => { refresh(); }, [refresh]);

  async function removeAsset(asset) {
    if (!asset?.asset_id || deletingId) return;
    if (!window.confirm("Delete this project asset and its private stored file?")) return;
    setDeletingId(asset.asset_id); setError(""); setNotice("");
    try {
      const response = await apiRequest({ method: "DELETE", path: "/" + encodeURIComponent(asset.asset_id) });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(explainUploadError(response.status, payload.detail));
      setAssets(current => current.filter(item => item.asset_id !== asset.asset_id));
      setNotice("Project asset and private file deleted.");
    } catch (err) { setError(err.message || "Could not delete project asset."); }
    finally { setDeletingId(""); }
  }

  function chooseFile(file) {
    setError(""); setNotice("");
    if (!file) { setSelectedFile(null); return; }
    if (file.size > MAX_BYTES) { setSelectedFile(null); setError("This file exceeds the current 50 MB free-storage upload limit."); if (inputRef.current) inputRef.current.value = ""; return; }
    if (!ACCEPTED.split(",").includes(file.type)) { setSelectedFile(null); setError("Unsupported file type. Choose MP4/WebM, JPG/PNG/WebP, MP3/WAV/MP4/OGG audio, or JSON."); if (inputRef.current) inputRef.current.value = ""; return; }
    setSelectedFile(file);
    if (!name.trim()) setName(file.name.replace(/\\.[^.]+$/, ""));
  }

  async function upload(event) {
    event.preventDefault();
    if (!projectId || !selectedFile || uploading) return;
    setUploading(true); setError(""); setNotice("");
    let storagePath = "";
    try {
      const { data: { user }, error: userError } = await supabase.auth.getUser();
      if (userError || !user) throw new Error("Sign in again before uploading project media.");
      const assetId = crypto.randomUUID();
      const safeName = selectedFile.name.replace(/[^a-zA-Z0-9._-]/g, "_").slice(0, 160) || "asset";
      storagePath = user.id + "/" + projectId + "/" + assetId + "/" + safeName;
      const uploaded = await supabase.storage.from("hifield-assets").upload(storagePath, selectedFile, { contentType: selectedFile.type, upsert: false });
      if (uploaded.error) throw new Error(uploaded.error.message || "Private storage upload failed.");
      const response = await apiRequest({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: name.trim() || selectedFile.name, asset_type: assetType, media_url: storagePath, metadata: { storage_bucket: "hifield-assets", storage_path: storagePath, original_filename: selectedFile.name, content_type: selectedFile.type, size_bytes: selectedFile.size, storage: "supabase-private", malware_scan_status: "not_scanned" } }) });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) { await supabase.storage.from("hifield-assets").remove([storagePath]); throw new Error(explainUploadError(response.status, payload.detail || payload.error)); }
      const signed = await supabase.storage.from("hifield-assets").createSignedUrl(storagePath, 3600);
      const asset = { ...payload, signed_url: signed.data?.signedUrl || null };
      setAssets(current => [asset, ...current.filter(item => item.asset_id !== asset.asset_id)]);
      setSelectedFile(null); setName("");
      if (inputRef.current) inputRef.current.value = "";
      setNotice("Asset uploaded to permanent private storage and linked to this project.");
    } catch (err) { setError(err.message || "Upload failed."); }
    finally { setUploading(false); }
  }

  if (!projectId) return <section className="asset-library"><div className="asset-library-empty"><FolderOpen size={28}/><h2>Select a project first</h2><p>Choose or create a project before managing its private assets.</p></div></section>;

  return <section className="asset-library">
    <div className="asset-library-header"><div><div className="eyebrow">PRIVATE PROJECT STORAGE</div><h2>Assets library</h2><p>Upload and manage private media for <b>{projectTitle || "your selected project"}</b>.</p></div><button type="button" className="outline-button" onClick={refresh} disabled={loading}><RefreshCw size={14}/>{loading ? "Refreshing…" : "Refresh"}</button></div>
    <div className="asset-security-note"><ShieldCheck size={18}/><span><b>Private by default; not malware-scanned.</b> Files are stored in Supabase Storage under your account and project. Access is owner-scoped and file types are checked, but uploads must be treated as untrusted until a malware scanner is configured.</span></div>
    <form className="asset-upload-panel" onSubmit={upload}>
      <div className="story-form-heading"><span>ADD PROJECT MEDIA</span><span className="draft-pill">MAX 50 MB</span></div>
      <div className="asset-upload-fields">
        <label>ASSET CATEGORY<select value={assetType} onChange={e => setAssetType(e.target.value)}>{TYPES.map(type => <option key={type} value={type}>{type[0].toUpperCase()+type.slice(1)}</option>)}</select></label>
        <label>DISPLAY NAME<input value={name} onChange={e => setName(e.target.value)} placeholder="Optional asset name" maxLength={200}/></label>
      </div>
      <input ref={inputRef} className="asset-file-input" type="file" accept={ACCEPTED} onChange={e => chooseFile(e.target.files?.[0] || null)}/>
      <div className="asset-file-row"><div><UploadCloud size={20}/><div><b>{selectedFile ? selectedFile.name : "Choose a media file"}</b><small>{selectedFile ? (selectedFile.size/1024/1024).toFixed(1)+" MB · "+selectedFile.type : "MP4, WebM, JPG, PNG, WebP, MP3, WAV, OGG or JSON"}</small></div></div><button type="button" className="outline-button" onClick={() => inputRef.current?.click()}>Browse files</button></div>
      <button type="submit" className="primary-button" disabled={!selectedFile || uploading}>{uploading ? "Uploading to private storage…" : "Upload to private storage"} <UploadCloud size={15}/></button>
    </form>
    {error && <div className="asset-message error"><AlertCircle size={16}/><span>{error}</span></div>}
    {notice && <div className="asset-message success"><ShieldCheck size={16}/><span>{notice}</span></div>}
    <div className="asset-list-heading"><div><h3>Project assets</h3><p>{assets.length} registered asset{assets.length === 1 ? "" : "s"}</p></div></div>
    {loading ? <div className="asset-list-empty">Loading project assets…</div> : assets.length ? <div className="asset-list">{assets.map(asset => <article className="asset-list-item" key={asset.asset_id}><span className="asset-list-icon"><AssetIcon type={asset.asset_type}/></span><div className="asset-list-copy"><b>{asset.name || "Untitled asset"}</b><small>{asset.asset_type || "asset"} · {asset.metadata?.original_filename || "Private project media"} · {asset.metadata?.malware_scan_status === "clean" ? "Scanner-cleared" : "Not malware-scanned"}</small></div>{asset.signed_url ? <a className="text-button" href={asset.signed_url} target="_blank" rel="noreferrer">Open file</a> : <span className="asset-scan-state"><AlertCircle size={13}/> Not scanned</span>}<button type="button" className="outline-button" onClick={() => removeAsset(asset)} disabled={!!deletingId}>{deletingId === asset.asset_id ? "Deleting…" : <><Trash2 size={13}/> Delete</>}</button></article>)}</div> : <div className="asset-list-empty"><FolderOpen size={24}/><b>No project assets yet</b><span>Uploaded project media will appear here and remain available after you sign in again.</span></div>}
  </section>;
}
