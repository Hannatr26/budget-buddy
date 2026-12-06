import { useEffect, useState } from "react";
import { supabase } from "./supabase";

export function AuthGate({ children }) {
  const [session, setSession] = useState(null);
  const [ready, setReady] = useState(false);
  const [mode, setMode] = useState(() => new URLSearchParams(location.search).get("recovery") === "1" ? "reset" : "login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    const { data: { subscription } } = supabase.auth.onAuthStateChange((event, next) => {
      setSession(next);
      if (event === "PASSWORD_RECOVERY") setMode("reset");
      if (event === "SIGNED_OUT") setMode("login");
      setReady(true);
    });
    return () => subscription.unsubscribe();
  }, []);
  function changeMode(next) { setMode(next); setError(""); setNotice(""); setPassword(""); setConfirm(""); }
  async function signOut() {
    const { error } = await supabase.auth.signOut({ scope: "local" });
    if (error) { setError("Sign out failed. Please retry."); return; }
    setSession(null); changeMode("login");
  }
  async function submit(e) {
    e.preventDefault(); if (busy) return;
    setBusy(true); setError(""); setNotice("");
    try {
      let result;
      if (["signup", "reset"].includes(mode) && password !== confirm) throw new Error("Passwords do not match.");
      if (mode === "login") result = await supabase.auth.signInWithPassword({ email: email.trim(), password });
      else if (mode === "signup") result = await supabase.auth.signUp({ email: email.trim(), password, options: { emailRedirectTo: location.origin + "/" } });
      else if (mode === "forgot") result = await supabase.auth.resetPasswordForEmail(email.trim(), { redirectTo: location.origin + "/?recovery=1" });
      else { if (!session) throw new Error("Open a fresh password recovery link from your email."); result = await supabase.auth.updateUser({ password }); }
      if (result.error) throw result.error;
      if (mode === "signup" && !result.data.session) { changeMode("login"); setNotice("Check your email to confirm your account before signing in."); }
      if (mode === "forgot") setNotice("If the account exists, check your email for the reset link.");
      if (mode === "reset") { history.replaceState(null, "", location.pathname); await signOut(); setNotice("Password updated. Sign in again."); }
      setPassword(""); setConfirm("");
    } catch (err) { setError(err.message || "Authentication failed."); }
    finally { setBusy(false); }
  }
  if (!ready) return <div className="loading-page">Checking session…</div>;
  if (session && mode !== "reset") return <>{error && <div className="error-box" role="alert">{error}</div>}{children(session, signOut)}</>;
  const title = {login:"Welcome back", signup:"Create account", forgot:"Reset your password", reset:"Choose a new password"}[mode];
  return <main className="auth-page"><section className="auth-card">
    <div className="brand">budgetbuddy<span>.</span></div><h1>{title}</h1><p className="muted">Your own private budget.</p>
    {error && <p className="error-box" role="alert">{error}</p>}{notice && <p className="success-box" role="status">{notice}</p>}
    <form onSubmit={submit}>
      {mode !== "reset" && <label>Email address<input type="email" autoComplete="email" value={email} onChange={e=>setEmail(e.target.value)} required /></label>}
      {mode !== "forgot" && <label>Password<input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} value={password} onChange={e=>setPassword(e.target.value)} required minLength={mode === "login" ? undefined : 8} /></label>}
      {["signup","reset"].includes(mode) && <label>Confirm password<input type="password" autoComplete="new-password" value={confirm} onChange={e=>setConfirm(e.target.value)} required minLength={8}/></label>}
      <button className="primary-button" disabled={busy}>{busy ? "Please wait…" : {login:"Sign in",signup:"Create account",forgot:"Send reset link",reset:"Save password"}[mode]}</button>
    </form>
    <div className="auth-links">{mode === "login" ? <><button className="secondary-button" onClick={()=>changeMode("signup")} disabled={busy}>Create account</button><button className="secondary-button" onClick={()=>changeMode("forgot")} disabled={busy}>Forgot password?</button></> : <button className="secondary-button" disabled={busy} onClick={()=>{if(mode === "reset" && session) signOut(); else {history.replaceState(null,"",location.pathname);changeMode("login");}}}>Back to sign in</button>}</div>
  </section></main>;
}
