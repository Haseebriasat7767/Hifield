import React, { useEffect, useState } from "react";
import { LockKeyhole, LogIn, ShieldCheck, UserPlus } from "lucide-react";
import { supabase } from "./supabaseClient.js";
import "./AuthGate.css";

export default function AuthGate({ children }) {
  const [session, setSession] = useState(null);
  const [mode, setMode] = useState("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [checking, setChecking] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    supabase.auth.getSession().then(({ data, error: sessionError }) => {
      if (!active) return;
      if (sessionError) setError("Could not restore your session. Please sign in again.");
      setSession(data?.session || null);
      setChecking(false);
    });
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, nextSession) => {
      if (active) setSession(nextSession);
    });
    return () => { active = false; subscription.unsubscribe(); };
  }, []);

  async function submit(event) {
    event.preventDefault();
    setBusy(true); setError(""); setNotice("");
    try {
      const result = mode === "register"
        ? await supabase.auth.signUp({ email: email.trim(), password, options: { emailRedirectTo: window.location.origin } })
        : await supabase.auth.signInWithPassword({ email: email.trim(), password });
      if (result.error) throw result.error;
      if (mode === "register" && !result.data.session) {
        setNotice("Account created. Check your email to confirm the address, then sign in.");
      } else if (!result.data.session) {
        throw new Error("No active session was returned. Check your email confirmation settings.");
      } else {
        setPassword("");
      }
    } catch (err) {
      setError(err?.message || "Authentication failed.");
    } finally {
      setBusy(false);
    }
  }

  async function signOut() {
    setError("");
    const { error: signOutError } = await supabase.auth.signOut();
    if (signOutError) setError(signOutError.message || "Could not sign out.");
  }

  if (checking) return <div className="auth-loading"><div className="auth-mark"><ShieldCheck size={24}/></div><span>SECURING YOUR STUDIO SESSION</span></div>;
  if (!session) return <main className="auth-screen"><section className="auth-card">
    <div className="auth-mark"><ShieldCheck size={24}/></div><div className="eyebrow">HIFIELD / PRIVATE STUDIO</div>
    <h1>{mode === "register" ? "Create your account." : "Welcome back."}</h1>
    <p>Sign in to access your projects, private media and production workspace.</p>
    <form onSubmit={submit}>
      <label>EMAIL ADDRESS<input type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} placeholder="you@example.com"/></label>
      <label>PASSWORD<input type="password" autoComplete={mode === "register" ? "new-password" : "current-password"} minLength={mode === "register" ? 12 : 1} required value={password} onChange={e => setPassword(e.target.value)} placeholder={mode === "register" ? "At least 12 characters" : "Your password"}/></label>
      {error && <div className="auth-error">{error}</div>}
      {notice && <div className="auth-notice">{notice}</div>}
      <button className="primary-button" type="submit" disabled={busy}>{busy ? "Please wait…" : mode === "register" ? "Create account" : "Sign in"} {mode === "register" ? <UserPlus size={15}/> : <LogIn size={15}/>}</button>
    </form>
    <button className="auth-mode-toggle" type="button" onClick={() => {setMode(mode === "login" ? "register" : "login");setError("");setNotice("");}}>{mode === "register" ? "Already have an account? Sign in" : "New to Hifield? Create an account"}</button>
    <div className="auth-footnote"><LockKeyhole size={13}/> Sessions are managed by Supabase Auth with automatic token refresh.</div>
  </section></main>;

  return <>{children}<button className="auth-signout" type="button" onClick={signOut} title={"Signed in as " + (session.user?.email || "user")}>Sign out</button></>;
}
