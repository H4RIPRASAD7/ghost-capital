"use client";

import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { pct, px, tone } from "@/lib/format";
import MiniChart from "@/components/MiniChart";
import { type Catalog, ParamFields } from "@/components/Algo";
import { Empty, Panel, Stat } from "@/components/ui";

const iso = (d: Date) => d.toISOString().slice(0, 10);

function Lab() {
  const sp = useSearchParams();
  const { data: cat } = usePoll<Catalog>("/api/algo/strategies", 0);
  const today = new Date();
  const [f, setF] = useState<any>({
    symbol: sp.get("symbol") || "SPY", strategy: sp.get("strategy") || "trend", params: {}, direction: "long", interval: "1d",
    start: iso(new Date(today.getTime() - 3 * 365 * 86400e3)), end: iso(today), initial_capital: 100000,
    sizing_mode: "risk_pct", risk_per_trade_pct: 1, stop_type: "atr", stop_value: 3, target_type: "r", target_value: 2, benchmark: "SPY",
  });
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (p: any) => setF({ ...f, ...p });
  const def = cat?.strategies.find((s) => s.key === f.strategy);
  const run = async () => {
    setBusy(true); setErr(null);
    try { setRes(await api("/api/algo/backtest", { method: "POST", body: f })); } catch (e: any) { setErr(e.message); setRes(null); }
    setBusy(false);
  };
  const st = res?.stats;
  const ccy = res?.data?.currency || "";
  const m = (v: number | null | undefined) => v == null ? "—" : `${v < 0 ? "-" : ""}${Math.abs(v).toLocaleString("en-US", { maximumFractionDigits: 2, minimumFractionDigits: 2 })} ${ccy}`;

  return (
    <div className="p-2 space-y-2">
      <div className="panel px-3 py-1.5 text-[12px] flex items-center gap-3"><span className="text-warn num border border-warn/40 px-1">HISTORICAL BACKTEST</span>
        <span className="text-dim">Runs on past prices only. Nothing here places orders or touches your paper account. Live algorithms are started from the Strategy Builder.</span></div>
      <div className="grid grid-cols-12 gap-2">
        <Panel className="col-span-4" title="Backtest settings">
          {!cat ? <Empty>Loading…</Empty> : (
            <div className="p-3 space-y-3">
              <div className="grid grid-cols-2 gap-2">
                <label><div className="lbl mb-1">Instrument</div><input className="inp w-full num uppercase" value={f.symbol} onChange={(e) => set({ symbol: e.target.value.toUpperCase() })} /></label>
                <label><div className="lbl mb-1">Strategy</div><select className="inp w-full" value={f.strategy} onChange={(e) => set({ strategy: e.target.value, params: {} })}>
                  {cat.strategies.map((s) => <option key={s.key} value={s.key}>{s.name}</option>)}</select></label>
                <label><div className="lbl mb-1">From</div><input type="date" className="inp w-full" value={f.start} onChange={(e) => set({ start: e.target.value })} /></label>
                <label><div className="lbl mb-1">To</div><input type="date" className="inp w-full" value={f.end} onChange={(e) => set({ end: e.target.value })} /></label>
                <label><div className="lbl mb-1">Timeframe</div><select className="inp w-full" value={f.interval} onChange={(e) => set({ interval: e.target.value })}>{cat.intervals.map((i) => <option key={i}>{i}</option>)}</select></label>
                <label><div className="lbl mb-1">Direction</div><select className="inp w-full" value={f.direction} onChange={(e) => set({ direction: e.target.value })}>
                  <option value="long">Long only</option><option value="short">Short only</option><option value="both">Both</option></select></label>
                <label><div className="lbl mb-1">Initial capital</div><input className="inp w-full num" type="number" value={f.initial_capital} onChange={(e) => set({ initial_capital: Number(e.target.value) })} /></label>
                <label><div className="lbl mb-1">Risk per trade %</div><input className="inp w-full num" type="number" step="0.1" value={f.risk_per_trade_pct} onChange={(e) => set({ risk_per_trade_pct: Number(e.target.value) })} /></label>
                <label><div className="lbl mb-1">Stop-loss</div><span className="flex gap-1"><select className="inp" value={f.stop_type} onChange={(e) => set({ stop_type: e.target.value })}><option value="atr">× ATR</option><option value="pct">%</option></select>
                  <input className="inp w-16 num" type="number" step="0.1" value={f.stop_value} onChange={(e) => set({ stop_value: Number(e.target.value) })} /></span></label>
                <label><div className="lbl mb-1">Take-profit (0 = none)</div><span className="flex gap-1"><select className="inp" value={f.target_type} onChange={(e) => set({ target_type: e.target.value })}><option value="r">× R</option><option value="pct">%</option></select>
                  <input className="inp w-16 num" type="number" step="0.1" value={f.target_value} onChange={(e) => set({ target_value: Number(e.target.value) })} /></span></label>
                <label><div className="lbl mb-1">Benchmark</div><input className="inp w-full num uppercase" value={f.benchmark} onChange={(e) => set({ benchmark: e.target.value.toUpperCase() })} /></label>
              </div>
              {f.strategy === "custom" ? (
                <label className="block"><div className="lbl mb-1">Strategy Lab rules</div><select className="inp w-full" value={f.params.lab_strategy_id ?? ""} onChange={(e) => set({ params: { lab_strategy_id: Number(e.target.value) } })}>
                  <option value="">Choose…</option>{cat.lab_strategies.map((l) => <option key={l.id} value={l.id}>{l.name}</option>)}</select></label>
              ) : def && <div><div className="lbl mb-1.5">Parameters</div><ParamFields defs={def.params} values={f.params} onChange={(params) => set({ params })} /></div>}
              <button className="btn !bg-acc/20 !border-acc/60" disabled={busy} onClick={run}>{busy ? "Running…" : "Run backtest"}</button>
              {err && <div className="text-down">{err}</div>}
              <p className="text-faint text-[11.5px]">Uses the same strategy code as live algorithms. Yahoo keeps about 60 days of 15m/30m bars and 2 years of 1h bars.</p>
            </div>)}
        </Panel>
        <div className="col-span-8 flex flex-col gap-2">
          {!res ? <Panel title="Results"><Empty>Choose an instrument, strategy and date range, then run.</Empty></Panel> : <>
            <Panel title={`${res.data.symbol} · ${res.data.interval} · ${new Date(res.data.from * 1000).toLocaleDateString()} – ${new Date(res.data.to * 1000).toLocaleDateString()} · ${res.data.bars} bars`} right={<span className="text-faint">{res.data.source} · amounts in {ccy}</span>}>
              <div className="grid grid-cols-4 border-b border-line">
                <Stat label="Total return" value={pct(st.total_return_pct)} cls={tone(st.total_return_pct)} sub={`final ${m(st.final_equity)}`} />
                <Stat label="Buy & hold" value={pct(st.buy_hold_return_pct)} cls={tone(st.buy_hold_return_pct)} />
                <Stat label={`Benchmark ${res.benchmark?.symbol || ""}`} value={res.benchmark ? pct(res.benchmark.return_pct) : "—"} cls={tone(res.benchmark?.return_pct)} />
                <Stat label="Max drawdown" value={pct(st.max_drawdown_pct)} cls="text-down" />
              </div>
              <div className="grid grid-cols-4">
                <Stat label="Trades" value={st.trades} />
                <Stat label="Win rate" value={pct(st.win_rate, false)} />
                <Stat label="Profit factor" value={st.profit_factor?.toFixed(2) ?? "—"} />
                <Stat label="Sharpe" value={st.sharpe?.toFixed(2) ?? "—"} sub={`CAGR ${pct(st.cagr_pct)}`} />
              </div>
            </Panel>
            <Panel title="Equity vs buy & hold vs benchmark">
              <MiniChart height={240} series={[
                { name: "Strategy", color: "#86a9d9", data: res.equity_curve },
                { name: "Buy & hold", color: "#8592a3", data: res.buy_hold_curve },
                ...(res.benchmark ? [{ name: res.benchmark.symbol, color: "#f0b90b", data: res.benchmark.curve }] : []),
              ]} />
              <MiniChart pct height={100} series={[{ name: "Drawdown", color: "#ea3943", data: res.drawdown }]} />
            </Panel>
            <Panel title={`Trades (${res.trades.length})`} bodyClass="overflow-auto max-h-[240px]">
              <table className="tbl"><thead><tr><th>Entry</th><th>Exit</th><th>Dir</th><th>Qty</th><th>Entry px</th><th>Exit px</th><th>Reason</th><th>Net P&L ({ccy})</th></tr></thead>
                <tbody>{res.trades.map((t: any, i: number) => <tr key={i}><td className="num">{new Date(t.entry_time * 1000).toLocaleString()}</td><td className="num">{new Date(t.exit_time * 1000).toLocaleString()}</td>
                  <td>{t.direction}</td><td className="num">{t.qty}</td><td className="num">{px(t.entry_price)}</td><td className="num">{px(t.exit_price)}</td><td className="text-dim">{t.exit_reason}</td>
                  <td className={`num ${tone(t.pnl)}`}>{t.pnl.toFixed(2)}</td></tr>)}</tbody></table>
            </Panel>
            <Panel title="Assumptions"><ul className="p-3 text-faint text-[12px] space-y-0.5">{[res.mode, ...res.assumptions, `Indicators warmed up on ${res.data.warmup_bars} bars before the start date.`].map((a: string) => <li key={a}>· {a}</li>)}</ul></Panel>
          </>}
        </div>
      </div>
    </div>
  );
}

export default function Page() { return <Suspense><Lab /></Suspense>; }
