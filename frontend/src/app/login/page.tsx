"use client";

import { useState } from "react";
import { api, setToken } from "@/lib/api";
import WolfLogo from "@/components/WolfLogo";

export default function Login() {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null); setBusy(true);
    try {
      const body = mode === "login" ? { email, password } : { email, password, display_name: name || email.split("@")[0] };
      const r = await api<{ token: string }>(`/api/auth/${mode}`, { method: "POST", body });
      setToken(r.token);
      location.href = "/";
    } catch (e: any) {
      setErr(e.message);
    } finally { setBusy(false); }
  };

  return (
    <div className="min-h-screen flex items-center justify-center">
      <form onSubmit={submit} className="panel w-[360px]">
        <div className="panel-h"><span className="flex items-center gap-2"><WolfLogo size={22} /> Ghost Capital</span><span className="text-warn num">PRACTICE MONEY</span></div>
        <div className="p-4 space-y-3">
          <div className="flex border-b border-line">
            <button type="button" className="tab" data-on={mode === "login"} onClick={() => setMode("login")}>Sign in</button>
            <button type="button" className="tab" data-on={mode === "register"} onClick={() => setMode("register")}>Create account</button>
          </div>
          {mode === "register" && (
            <label className="block"><div className="lbl mb-1">Display name</div>
              <input className="inp w-full" value={name} onChange={(e) => setName(e.target.value)} /></label>
          )}
          <label className="block"><div className="lbl mb-1">Email</div>
            <input className="inp w-full" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
          <label className="block"><div className="lbl mb-1">Password {mode === "register" && "(min 8 characters)"}</div>
            <input className="inp w-full" type="password" required minLength={mode === "register" ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          {err && <div className="text-down">{err}</div>}
          <button className="btn w-full !bg-acc/20 !border-acc/60" disabled={busy}>{busy ? "…" : mode === "login" ? "Sign in" : "Create account with $100,000 paper capital"}</button>
          <p className="text-faint text-[12px] leading-snug">Simulated trading only. No real money, no broker connection. Market data is labelled live, delayed or unavailable.</p>
        </div>
      </form>
    </div>
  );
}
