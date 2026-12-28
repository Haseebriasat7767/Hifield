import React, { useEffect, useState } from "react";
import { LockKeyhole, LogIn, ShieldCheck, UserPlus } from "lucide-react";
import "./AuthGate.css";

const ACCESS_KEY = "hifield-access-token";
const REFRESH_KEY = "hifield-refresh-token";

export default function AuthGate({ apiBase, children }) {
  const [user, setUser] = useState(null);
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(true);
  const [error, setError] = useState("");
  const demoMode = import.meta.env.VITE_HIFIELD_DEMO_MODE === "true";

  useEffect(() => {
    if (demoMode) { setChecking(false); return; }
    let active = true;
    const token = localStorage.getItem(ACCESS_KEY);
    if (!token) { setChecking(false); return () => { active = false; }; }
    fetch(apiBase + "/api/v1/platform/auth/me", { headers: { Authorization: "Bearer " + token } })
      .then(async response => {
        if (!response.ok) throw new Error("Session expired. Please sign in again.");
        return response.json();
      })
      .then(profile => { if (active) setUser(profile); })
      .catch(() => {
        if (!active) return;
        localStorage.removeItem(ACCESS_KEY); localStorage.removeItem(REFRESH_KEY);
      })
      .finally(() => { if (active) setChecking(false); });
    return () => { active = false; };
  }, [apiBase, demoMode]);

  async function submit(event) {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      const response = await fetch(apiBase + "/api/v1/platform/auth/" + (mode === "register" ? "register" : "login"), {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email: email.trim(), password })
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || "Authentication failed.");
      if (!payload.access_token || !payload.refresh_token || !payload.user) throw new Error("The authentication service returned an incomplete session.");
      localStorage.setItem(ACCESS_KEY, payload.access_token);
      localStorage.setItem(REFRESH_KEY, payload.refresh_token);
      setUser(payload.user); setPassword("");
    } catch (err) { setError(err.message || "Authentication failed."); }
    finally { setBusy(false); }
  }

  async function signOut() {
    const token = localStorage.getItem(ACCESS_KEY);
    try {
      await fetch(apiBase + "/api/v1/platform/auth/logout", { method: "POST", headers: token ? { Authorization: "Bearer " + token } : {} });
    } catch {}
    localStorage.removeItem(ACCESS_KEY); localStorage.removeItem(REFRESH_KEY);
    setUser(null); setPassword(""); setError("");
  }

  if (demoMode) return <><div className="auth-demo-banner">PREVIEW MODE · Authentication and cloud generation are not connected yet.</div>{children}</>;
  if (checking) return <div className="auth-loading"><div className="auth-mark"><ShieldCheck size={24}/></div><span>SECURING YOUR STUDIO SESSION</span></div>;
  if (!user) return <main className="auth-screen"><section className="auth-card">
    <div className="auth-mark"><ShieldCheck size={24}/></div><div className="eyebrow">HIFIELD / PRIVATE STUDIO</div>
    <h1>{mode === "register" ? "Create your account." : "Welcome back."}</h1>
    <p>Sign in to access your projects, private media and production workspace.</p>
    <form onSubmit={submit}>
      <label>EMAIL ADDRESS<input type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com"/></label>
      <label>PASSWORD<input type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} minLength={mode === "register" ? 12 : 1} required value={password} onChange={e => setPassword(e.target.value)} placeholder={mode === "register" ? "At least 12 characters" : "Your password"}/></label>
      {error && <div className="auth-error">{error}</div>}
      <button className="primary-button" type="submit" disabled={busy}>{busy ? "Please wait…" : mode === "register" ? "Create account" : "Sign in"} {mode === "register" ? <UserPlus size={15}/> : <LogIn size={15}/>}</button>
    </form>
    <button className="auth-mode-toggle" type="button" onClick={() => {setMode(mode === "login" ? "register" : "login");setError("");}}>{mode === "register" ? "Already have an account? Sign in" : "New to Hifield? Create an account"}</button>
    <div className="auth-footnote"><LockKeyhole size={13}/> Account sessions are protected with rotating refresh tokens.</div>
  </section></main>;

  return <>{children}<button className="auth-signout" type="button" onClick={signOut} title={"Signed in as " + (user.email || "user")}>Sign out</button></>;
}
