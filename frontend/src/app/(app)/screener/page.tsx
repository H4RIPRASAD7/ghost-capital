"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { ago, pct, px, tone, vol } from "@/lib/format";
import { Empty, Panel } from "@/components/ui";

type Field = { key: string; label: string; group: string; unit: string };
type Filter = { field: string; op: string; value: string };
type Screen = { id: number; name: string; filters: Filter[] };

const PRESETS: { name: string; filters: Filter[] }[] = [
  { name: "Value", filters: [{ field: "pe", op: "<", value: "18" }, { field: "price_to_book", op: "<", value: "3" }, { field: "roe", op: ">", value: "12" }] },
  { name: "Growth", filters: [{ field: "revenue_growth", op: ">", value: "15" }, { field: "earnings_growth", op: ">", value: "15" }] },
  { name: "Income", filters: [{ field: "dividend_yield", op: ">", value: "2.5" }, { field: "debt_to_equity", op: "<", value: "150" }] },
  { name: "Oversold", filters: [{ field: "rsi14", op: "<", value: "35" }] },
  { name: "Momentum", filters: [{ field: "above_sma50", op: "=", value: "true" }, { field: "above_sma200", op: "=", value: "true" }, { field: "pct_from_52w_high", op: ">", value: "-5" }] },
  { name: "Golden cross", filters: [{ field: "ma_cross", op: "=", value: "golden" }] },
];

const COLS: [string, string, (v: any) => string][] = [
  ["price", "Price", (v) => px(v)], ["change_1d", "1D", (v) => pct(v)], ["market_cap", "Mkt cap", (v) => (v ? "$" + vol(v) : "—")],
  ["pe", "P/E", (v) => num(v)], ["forward_pe", "Fwd P/E", (v) => num(v)], ["eps", "EPS", (v) => num(v)],
  ["revenue_growth", "Rev gr", (v) => pct(v)], ["roe", "ROE", (v) => pct(v, false)], ["debt_to_equity", "D/E %", (v) => num(v, 0)],
  ["dividend_yield", "Div yld", (v) => pct(v, false)], ["price_to_book", "P/B", (v) => num(v)], ["free_cash_flow", "FCF", (v) => (v ? "$" + vol(v) : "—")],
  ["rsi14", "RSI", (v) => num(v, 0)], ["rel_volume", "Rel vol", (v) => num(v)], ["pct_from_52w_high", "vs 52w hi", (v) => pct(v)],
  ["macd_cross", "MACD x", (v) => v || "—"], ["ma_cross", "50/200", (v) => v || "—"],
];
function num(v: any, d = 2) { return v === null || v === undefined ? "—" : Number(v).toFixed(d); }

export default function Screener() {
  const { data: meta } = usePoll<{ fields: Field[]; ops: string[] }>("/api/research/screener/fields", 0);
  const { data: status, reload: reloadStatus } = usePoll<any>("/api/research/screener/status", 5000);
  const { data: saved, reload: reloadSaved } = usePoll<Screen[]>("/api/research/screens", 0);
  const [filters, setFilters] = useState<Filter[]>(PRESETS[0].filters);
  const [sort, setSort] = useState("market_cap");
  const [res, setRes] = useState<{ universe: number; matches: number; rows: any[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const run = async (f = filters) => {
    setErr(null);
    try { setRes(await api("/api/research/screener/run", { method: "POST", body: { filters: f, sort, descending: true } })); }
    catch (e: any) { setErr(e.message); }
  };
  useEffect(() => { run(); /* eslint-disable-next-line */ }, [sort, status?.rows]);

  const fieldMeta = (k: string) => meta?.fields.find((f) => f.key === k);
  const save = async () => { const n = prompt("Name this screen"); if (n) { await api("/api/research/screens", { method: "POST", body: { name: n, filters } }); reloadSaved(); } };

  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className="col-span-4" title="Filters" right={<span className="flex gap-2"><button className="text-acc" onClick={save}>Save</button><button className="text-dim" onClick={() => setFilters([])}>Clear</button></span>}>
        <div className="p-2 space-y-2">
          <div className="flex flex-wrap gap-1">
            {PRESETS.map((p) => <button key={p.name} className="btn !py-0.5" onClick={() => { setFilters(p.filters); run(p.filters); }}>{p.name}</button>)}
            {saved?.map((s) => (
              <span key={s.id} className="btn !py-0.5 !border-acc/50 flex gap-1.5">
                <button onClick={() => { setFilters(s.filters); run(s.filters); }}>{s.name}</button>
                <button className="text-faint hover:text-down" onClick={async () => { await api(`/api/research/screens/${s.id}`, { method: "DELETE" }); reloadSaved(); }}>✕</button>
              </span>))}
          </div>
          {filters.map((f, i) => {
            const m = fieldMeta(f.field);
            const set = (patch: Partial<Filter>) => setFilters(filters.map((x, j) => (j === i ? { ...x, ...patch } : x)));
            return (
              <div key={i} className="flex gap-1 items-center">
                <select className="inp flex-1 min-w-0" value={f.field} onChange={(e) => set({ field: e.target.value })}>
                  {["Fundamental", "Technical"].map((g) => <optgroup key={g} label={g}>{meta?.fields.filter((x) => x.group === g).map((x) => <option key={x.key} value={x.key}>{x.label}</option>)}</optgroup>)}
                </select>
                <select className="inp w-14" value={f.op} onChange={(e) => set({ op: e.target.value })}>{meta?.ops.map((o) => <option key={o}>{o}</option>)}</select>
                {m?.unit === "bool" ? (
                  <select className="inp w-20" value={f.value} onChange={(e) => set({ value: e.target.value })}><option value="true">yes</option><option value="false">no</option></select>
                ) : m?.unit.includes("/") ? (
                  <select className="inp w-20" value={f.value} onChange={(e) => set({ value: e.target.value })}>{m.unit.split("/").map((u) => <option key={u}>{u}</option>)}</select>
                ) : (
                  <input className="inp w-20 num" value={f.value} onChange={(e) => set({ value: e.target.value })} />
                )}
                <span className="text-faint w-6 text-[11px]">{m?.unit && !m.unit.includes("/") && m.unit !== "bool" ? m.unit : ""}</span>
                <button className="text-faint hover:text-down" onClick={() => setFilters(filters.filter((_, j) => j !== i))}>✕</button>
              </div>);
          })}
          <div className="flex gap-2">
            <button className="btn" onClick={() => setFilters([...filters, { field: "pe", op: "<", value: "20" }])}>+ Add filter</button>
            <button className="btn !bg-acc/20 !border-acc/60" onClick={() => run()}>Run screen</button>
          </div>
          {err && <div className="text-down">{err}</div>}
          <div className="border-t border-line pt-2 text-faint text-[12px] leading-snug space-y-1">
            <div>Universe: US stocks and ETFs in the app ({status?.rows ?? 0} with data). Add more by looking a symbol up in the search bar.</div>
            <div>Data: Yahoo Finance. Updated {status?.last_updated ? ago(status.last_updated) : "never"}{status?.running ? ` · refreshing ${status.done}/${status.total}` : ""}.
              {" "}<button className="text-acc" disabled={status?.running} onClick={async () => { await api("/api/research/screener/refresh", { method: "POST" }); reloadStatus(); }}>Refresh now</button></div>
            <div>A stock with a missing value never passes that filter.</div>
          </div>
        </div>
      </Panel>
      <Panel className="col-span-8" title={`Results ${res ? `· ${res.matches} of ${res.universe}` : ""}`} bodyClass="overflow-auto max-h-[calc(100vh-140px)]"
        right={<span className="flex items-center gap-1"><span className="text-faint">Sort</span>
          <select className="inp !py-0" value={sort} onChange={(e) => setSort(e.target.value)}>{COLS.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></span>}>
        {!res?.universe ? <Empty>{status?.running ? `Building screener data… ${status.done}/${status.total}` : "No screener data yet. Click Refresh now (takes a few minutes the first time)."}</Empty>
          : !res.rows.length ? <Empty>No matches.</Empty> : (
            <table className="tbl">
              <thead><tr><th>Symbol</th>{COLS.map(([k, l]) => <th key={k}>{l}</th>)}</tr></thead>
              <tbody>{res.rows.map((r) => (
                <tr key={r.symbol}>
                  <td><Link href={`/fundamental?symbol=${r.symbol}`} className="num font-semibold hover:text-acc">{r.symbol}</Link>
                    <span className="text-faint ml-1.5 text-[11.5px]">{(r.sector || r.asset_class || "").slice(0, 14)}</span></td>
                  {COLS.map(([k, , fmt]) => <td key={k} className={`num ${["change_1d", "pct_from_52w_high", "revenue_growth"].includes(k) ? tone(r[k]) : ""}`}>{fmt(r[k])}</td>)}
                </tr>))}</tbody>
            </table>)}
      </Panel>
    </div>
  );
}
