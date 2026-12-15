"use client";

import { useState } from "react";
import { api, setToken } from "@/lib/api";
import WolfLogo from "@/components/WolfLogo";
import Icon from "@/components/Icon";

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
    <div className="min-h-screen flex items-center justify-center p-6 relative overflow-hidden">
      {/* soft steel-blue glow behind the card */}
      <div className="pointer-events-none absolute -top-40 -left-40 w-[620px] h-[620px] rounded-full bg-acc/10 blur-3xl" />
      <div className="pointer-events-none absolute -bottom-48 -right-40 w-[560px] h-[560px] rounded-full bg-acc/5 blur-3xl" />
      <div className="relative grid md:grid-cols-2 gap-10 items-center w-full max-w-[960px]">
        <div className="hidden md:block">
          <WolfLogo size={88} />
          <h1 className="text-[38px] font-semibold mt-5 leading-tight">Ghost<span className="text-acc">Capital</span></h1>
          <p className="text-dim text-[16px] mt-3 leading-relaxed max-w-[400px]">
            Practise trading US, UK and Indian shares and crypto with $100,000 of pretend money. Real prices, real costs, zero risk.
          </p>
          <ul className="mt-6 space-y-3 text-[14px]">
            {[["cart", "Buy and sell in plain English, or switch to the full Pro terminal"],
              ["bot", "Robots run strategies backtested on 10 years of real prices"],
              ["shieldCheck", "Practice money only. Nothing is ever sent to a broker"]].map(([ic, t]) => (
              <li key={t} className="flex items-center gap-3"><span className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-acc/15 text-acc"><Icon name={ic} size={16} /></span><span className="text-dim">{t}</span></li>
            ))}
          </ul>
        </div>
        <form onSubmit={submit} className="s-card !p-0 w-full max-w-[400px] md:justify-self-end shadow-2xl">
          <div className="px-6 pt-6 pb-2 flex items-center gap-3 md:hidden"><WolfLogo size={36} /><span className="text-[20px] font-semibold">Ghost<span className="text-acc">Capital</span></span></div>
          <div className="px-6 pt-5">
            <div className="flex gap-1 p-1 rounded-lg bg-panel2 border border-line">
              {(["login", "register"] as const).map((m) => (
                <button key={m} type="button" onClick={() => { setMode(m); setErr(null); }}
                  className={`flex-1 py-1.5 rounded-md text-[13.5px] ${mode === m ? "bg-panel text-txt shadow" : "text-dim hover:text-txt"}`}>
                  {m === "login" ? "Sign in" : "Create account"}
                </button>
              ))}
            </div>
          </div>
          <div className="p-6 space-y-4">
            {mode === "register" && (
              <label className="block"><div className="text-[13px] text-dim mb-1.5">Your name</div>
                <input className="s-inp w-full" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" /></label>
            )}
            <label className="block"><div className="text-[13px] text-dim mb-1.5">Email</div>
              <input className="s-inp w-full" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="email" /></label>
            <label className="block"><div className="text-[13px] text-dim mb-1.5">Password{mode === "register" && <span className="text-faint"> (at least 8 characters)</span>}</div>
              <input className="s-inp w-full" type="password" required minLength={mode === "register" ? 8 : 1} value={password} onChange={(e) => setPassword(e.target.value)}
                autoComplete={mode === "login" ? "current-password" : "new-password"} /></label>
            {err && <div className="text-down text-[13px]">{err}</div>}
            <button className="s-btn s-pri w-full" disabled={busy}>{busy ? "One moment…" : mode === "login" ? "Sign in" : "Create account with $100,000 practice money"}</button>
            <p className="text-faint text-[12px] leading-snug text-center">Simulated trading only. Prices are labelled live, delayed or unavailable.</p>
          </div>
        </form>
      </div>
    </div>
  );
}
