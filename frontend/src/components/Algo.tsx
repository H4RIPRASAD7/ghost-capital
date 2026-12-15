"use client";

import { useState } from "react";
import { api } from "@/lib/api";

export type ParamDef = { key: string; label: string; default: number; min: number; max: number; step: number; help: string };
export type StrategyDef = { key: string; name: string; summary: string; entry_rules: string; exit_rules: string; indicators: string[]; params: ParamDef[] };
export type Catalog = { strategies: StrategyDef[]; lab_strategies: { id: number; name: string }[]; intervals: string[]; risk_defaults: Record<string, any> };
export type AlgoT = {
  id: number; name: string; account_id: number; strategy: string; strategy_name: string; params: Record<string, number>;
  symbols: string[]; interval: string; direction: string; risk: Record<string, any>; status: "RUNNING" | "PAUSED" | "STOPPED";
  status_reason: string | null; last_tick_at: string | null; realized_pnl: number; unrealized_pnl: number | null;
  open_positions: number; closed_trades: number; signals_24h: number; created_at: string;
  invested_usd: number; budget_usd: number | null;
};

export const PRESETS: Record<string, string[]> = {
  "US large caps": ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM"],
  "US ETFs": ["SPY", "QQQ", "IWM", "DIA", "GLD"],
  "UK (LSE)": ["SHEL.L", "AZN.L", "HSBA.L", "ULVR.L", "BP.L", "GSK.L", "RIO.L", "ISF.L"],
  "India (NSE)": ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "NIFTYBEES.NS"],
  "Crypto (24/7)": ["BTC-USD", "ETH-USD", "SOL-USD"],
};

export function StatusPill({ s }: { s: string }) {
  const cls = s === "RUNNING" ? "text-up border-up/50" : s === "PAUSED" ? "text-warn border-warn/50" : "text-dim border-line2";
  return <span className={`num text-[11px] border px-1.5 py-[1px] ${cls}`}>{s === "RUNNING" ? "● " : ""}{s}</span>;
}

export function AlgoControls({ a, onDone, compact = false }: { a: AlgoT; onDone: () => void; compact?: boolean }) {
  const [busy, setBusy] = useState(false);
  const act = async (path: string, body?: object) => {
    setBusy(true);
    try { await api(`/api/algo/algos/${a.id}/${path}`, { method: "POST", body }); } catch (e: any) { alert(e.message); }
    setBusy(false); onDone();
  };
  const stop = () => {
    const flatten = confirm(`Stop "${a.name}"?\n\nOK = stop AND close this algorithm's open positions at market.\nCancel = choose "stop only" next.`);
    if (flatten) return act("stop", { cancel_orders: true, flatten: true });
    if (confirm(`Stop "${a.name}" but KEEP its open positions (its working orders are cancelled)?`)) act("stop", { cancel_orders: true, flatten: false });
  };
  const b = `btn !py-0.5 ${compact ? "!px-1.5 text-[11.5px]" : ""}`;
  return (
    <span className="flex gap-1">
      {a.status === "STOPPED" && <button disabled={busy} className={`${b} !border-up/60 !text-up`} onClick={() => act("start")}>▶ Start</button>}
      {a.status === "RUNNING" && <button disabled={busy} className={`${b} !border-warn/60 !text-warn`} onClick={() => act("pause")}>❚❚ Pause</button>}
      {a.status === "PAUSED" && <button disabled={busy} className={`${b} !border-up/60 !text-up`} onClick={() => act("resume")}>▶ Resume</button>}
      {a.status !== "STOPPED" && <button disabled={busy} className={`${b} !border-down/60 !text-down`} onClick={stop}>■ Stop</button>}
      {a.status === "RUNNING" && <button disabled={busy} className={b} title="Evaluate now instead of waiting for the next check" onClick={() => act("run-now")}>↻ Check now</button>}
    </span>
  );
}

export function KillSwitch({ onDone }: { onDone: () => void }) {
  const [busy, setBusy] = useState(false);
  const kill = async () => {
    if (!confirm("EMERGENCY KILL SWITCH\n\nStops ALL algorithms and cancels ALL their working orders.\n\nContinue?")) return;
    const flatten = confirm("Also close every position the algorithms hold, at market?\n\nOK = close them. Cancel = leave positions open.\n(Your manual positions are never touched.)");
    setBusy(true);
    try {
      const r = await api<any>("/api/algo/kill", { method: "POST", body: { flatten } });
      alert(`Kill switch done: ${r.stopped} algorithm(s) stopped, ${r.cancelled_orders} order(s) cancelled${flatten ? `, ${r.flattened.length} position(s) closed` : ""}.`);
    } catch (e: any) { alert(e.message); }
    setBusy(false); onDone();
  };
  return <button disabled={busy} onClick={kill} className="px-3 py-1 font-semibold tracking-wider text-[12px] bg-down/85 hover:bg-down text-white border border-down">⏻ EMERGENCY KILL SWITCH</button>;
}

export function ParamFields({ defs, values, onChange }: { defs: ParamDef[]; values: Record<string, number>; onChange: (v: Record<string, number>) => void }) {
  return (
    <div className="grid grid-cols-3 gap-2">
      {defs.map((p) => (
        <label key={p.key} title={p.help || `${p.min} to ${p.max}`}>
          <div className="lbl mb-1 truncate">{p.label}</div>
          <input className="inp w-full num" type="number" step={p.step} min={p.min} max={p.max}
            value={values[p.key] ?? p.default} onChange={(e) => onChange({ ...values, [p.key]: Number(e.target.value) })} />
        </label>))}
    </div>
  );
}

export function SymbolPicker({ value, onChange, max = 25 }: { value: string[]; onChange: (v: string[]) => void; max?: number }) {
  const [txt, setTxt] = useState("");
  const add = (syms: string[]) => onChange([...new Set([...value, ...syms.map((s) => s.trim().toUpperCase()).filter(Boolean)])].slice(0, max));
  return (
    <div className="space-y-1.5">
      <div className="flex flex-wrap gap-1">
        {value.map((s) => <span key={s} className="num text-[12px] border border-line2 px-1.5 py-[1px] flex items-center gap-1">{s}
          <button className="text-faint hover:text-down" onClick={() => onChange(value.filter((x) => x !== s))}>✕</button></span>)}
        {!value.length && <span className="text-faint">No instruments yet</span>}
      </div>
      <div className="flex gap-1 flex-wrap items-center">
        <input className="inp !py-0.5 w-40 num uppercase" placeholder="Add symbol + Enter" value={txt} onChange={(e) => setTxt(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && txt) { add(txt.split(/[ ,]+/)); setTxt(""); } }} />
        {Object.entries(PRESETS).map(([k, v]) => <button key={k} className="btn !py-0 !px-1.5 text-[11.5px]" onClick={() => add(v)}>+ {k}</button>)}
        {value.length > 0 && <button className="text-faint text-[11.5px] hover:text-down" onClick={() => onChange([])}>clear</button>}
      </div>
    </div>
  );
}

export function LiveBanner() {
  return <div className="panel px-3 py-1.5 text-[12px] flex items-center gap-3"><span className="text-up num border border-up/40 px-1">LIVE PAPER TRADING</span>
    <span className="text-dim">Algorithms place simulated orders in your existing paper account through the same engine as your manual trades. Manual and algo trades share cash and buying power.</span></div>;
}
