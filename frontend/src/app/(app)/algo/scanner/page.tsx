"use client";

import Link from "next/link";
import { useState } from "react";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { pct, px, tone } from "@/lib/format";
import { localPx } from "@/lib/ccy";
import { type Catalog, ParamFields, PRESETS, SymbolPicker } from "@/components/Algo";
import { Empty, Panel } from "@/components/ui";

export default function Scanner() {
  const { data: cat } = usePoll<Catalog>("/api/algo/strategies", 0);
  const [strategy, setStrategy] = useState("momentum");
  const [params, setParams] = useState<Record<string, number>>({});
  const [interval, setIntervalV] = useState("1d");
  const [direction, setDirection] = useState("both");
  const [symbols, setSymbols] = useState<string[]>([...PRESETS["US large caps"], ...PRESETS["UK (LSE)"].slice(0, 4), ...PRESETS["India (NSE)"].slice(0, 4)]);
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const def = cat?.strategies.find((s) => s.key === strategy);
  const run = async () => {
    setBusy(true); setErr(null);
    try { setRes(await api("/api/algo/scan", { method: "POST", body: { strategy, params, interval, direction, symbols } })); }
    catch (e: any) { setErr(e.message); } setBusy(false);
  };
  const hits = (res?.rows || []).filter((r: any) => r.signal && r.signal !== "—");
  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className="col-span-4" title="Scan settings">
        {!cat ? <Empty>Loading…</Empty> : (
          <div className="p-3 space-y-3">
            <div className="grid grid-cols-3 gap-2">
              <label className="col-span-3"><div className="lbl mb-1">Strategy</div>
                <select className="inp w-full" value={strategy} onChange={(e) => { setStrategy(e.target.value); setParams({}); }}>
                  {cat.strategies.filter((s) => s.key !== "custom").map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}</select></label>
              <label><div className="lbl mb-1">Bars</div><select className="inp w-full" value={interval} onChange={(e) => setIntervalV(e.target.value)}>{cat.intervals.map((i) => <option key={i}>{i}</option>)}</select></label>
              <label className="col-span-2"><div className="lbl mb-1">Direction</div><select className="inp w-full" value={direction} onChange={(e) => setDirection(e.target.value)}>
                <option value="both">Long and short</option><option value="long">Long only</option><option value="short">Short only</option></select></label>
            </div>
            {def && <ParamFields defs={def.params} values={params} onChange={setParams} />}
            <div><div className="lbl mb-1">Universe</div><SymbolPicker value={symbols} onChange={setSymbols} max={60} /></div>
            <button className="btn !bg-acc/20 !border-acc/60" disabled={busy || !symbols.length} onClick={run}>{busy ? `Scanning ${symbols.length}…` : "Run scan"}</button>
            {err && <div className="text-down">{err}</div>}
            <p className="text-faint text-[12px]">Reads the last <b>closed</b> bar for each instrument, using the same strategy code the live algorithms run. Nothing is traded.</p>
          </div>)}
      </Panel>
      <Panel className="col-span-8" title={res ? `Results · ${hits.length} signal${hits.length === 1 ? "" : "s"} of ${res.rows.length}` : "Results"} bodyClass="overflow-auto"
        right={hits.length > 0 && <Link className="btn !py-0.5" href={`/algo/builder?strategy=${strategy}`}>Create algo from this strategy</Link>}>
        {!res ? <Empty>Run a scan to see which instruments have a signal right now.</Empty> : (
          <table className="tbl"><thead><tr><th>Symbol</th><th>Signal (last closed bar)</th><th>Close</th><th>Chg</th><th>RSI</th><th>Rel vol</th><th>ATR</th><th>Entries (10 bars)</th><th>Bar</th></tr></thead>
            <tbody>{[...res.rows].sort((a: any, b: any) => (b.signal && b.signal !== "—" ? 1 : 0) - (a.signal && a.signal !== "—" ? 1 : 0)).map((r: any) => (
              <tr key={r.symbol}>
                <td><Link href={`/terminal?symbol=${r.symbol}`} className="num font-semibold hover:text-acc">{r.symbol}</Link><span className="text-faint ml-1.5 text-[11.5px]">{(r.name || "").slice(0, 18)}</span></td>
                {r.status !== "OK" ? <td colSpan={8} className="!text-left text-faint">not enough {res.interval} history ({r.bars} closed bars)</td> : <>
                  <td className={`num font-semibold ${r.signal.includes("LONG ENTRY") ? "text-up" : r.signal.includes("SHORT ENTRY") ? "text-down" : r.signal.includes("EXIT") ? "text-warn" : "text-faint"}`}>{r.signal}</td>
                  <td className="num">{localPx(r.close, r.currency)}</td><td className={`num ${tone(r.change_pct)}`}>{pct(r.change_pct)}</td>
                  <td className="num">{r.rsi?.toFixed(0) ?? "—"}</td><td className="num">{r.rvol?.toFixed(2) ?? "—"}</td><td className="num">{px(r.atr)}</td>
                  <td className="num">{r.entries_last_10_bars}</td><td className="num text-faint">{new Date(r.bar_time * 1000).toLocaleString()}</td></>}
              </tr>))}</tbody></table>)}
        {res && <div className="px-3 py-1.5 text-faint text-[11.5px]">{res.note}</div>}
      </Panel>
    </div>
  );
}
