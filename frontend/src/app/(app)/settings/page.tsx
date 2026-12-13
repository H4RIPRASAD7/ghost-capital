"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import type { Summary } from "@/lib/types";
import { Panel } from "@/components/ui";

const FIELDS = [
  ["commission_per_share", "Equity commission per share ($)"],
  ["commission_min", "Minimum commission per order ($)"],
  ["commission_max_pct", "Maximum commission (fraction of notional)"],
  ["crypto_commission_pct", "Crypto commission (fraction of notional)"],
  ["slippage_bps", "Base slippage (basis points)"],
  ["participation_rate", "Max fill per tick (fraction of avg minute volume)"],
  ["fx_fee_bps", "Currency conversion fee for GBP/INR trades (bps)"],
] as const;

export default function Settings() {
  const { data: s, reload } = usePoll<Summary>("/api/account/summary", 0);
  const { data: st } = usePoll<{ providers: { name: string; status: string; note: string }[] }>("/api/market/status", 0);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => { if (s) setVals(Object.fromEntries(FIELDS.map(([k]) => [k, String(s.settings[k])]))); }, [s]);

  const save = async (extra: object = {}) => {
    setMsg(null);
    try { await api("/api/account/settings", { method: "PATCH", body: { ...vals, ...extra } }); setMsg("Saved."); reload(); }
    catch (e: any) { setMsg(e.message); }
  };
  const reset = async () => {
    if (!confirm("Reset the paper account? This cancels all working orders, removes all positions and restores starting cash. History is kept in the audit trail.")) return;
    await api("/api/account/reset", { method: "POST" }); setMsg("Account reset."); reload();
  };

  return (
    <div className="p-2 grid grid-cols-2 gap-2 max-w-[1100px]">
      <Panel title="Simulation costs">
        <div className="p-3 space-y-2">
          {FIELDS.map(([k, l]) => (
            <label key={k} className="flex items-center justify-between gap-3"><span className="text-dim">{l}</span>
              <input className="inp num w-32 text-right" value={vals[k] ?? ""} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} /></label>
          ))}
          <button className="btn" onClick={() => save()}>Save costs</button>
          {msg && <span className="ml-3 text-dim">{msg}</span>}
        </div>
      </Panel>
      <Panel title="Account mode">
        <div className="p-3 space-y-3 text-dim leading-relaxed">
          <p><span className="text-txt">Cash account</span>: long only, you can spend the cash you have.</p>
          <p><span className="text-txt">Margin account</span> (Reg T style): 50% initial margin on long and short exposure, so up to 2x leverage and short selling.</p>
          <div className="flex items-center gap-3">
            <span>Current: <span className="text-txt">{s?.margin_enabled ? "Margin" : "Cash"}</span></span>
            <button className="btn" onClick={() => save({ margin_enabled: !s?.margin_enabled })}>{s?.margin_enabled ? "Switch to cash" : "Enable margin"}</button>
          </div>
        </div>
      </Panel>
      <Panel title="Market data">
        <div className="p-3 space-y-2">
          {st?.providers.map((p) => <div key={p.name}><span className="text-txt">{p.name}</span> <span className={p.status === "LIVE" ? "text-up" : "text-warn"}>{p.status}</span><div className="text-faint">{p.note}</div></div>)}
          <p className="text-faint">Add a free Finnhub key as FINNHUB_API_KEY in backend/.env for live US stock quotes. Keys are never sent to the browser.</p>
        </div>
      </Panel>
      <Panel title="Danger zone">
        <div className="p-3"><button className="btn !border-down/60 !text-down" onClick={reset}>Reset paper account to starting cash</button></div>
      </Panel>
    </div>
  );
}
