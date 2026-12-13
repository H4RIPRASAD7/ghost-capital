"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { money, pct, px, tone } from "@/lib/format";
import MiniChart from "@/components/MiniChart";
import { Empty, Panel, Stat } from "@/components/ui";

type Operand = { price?: string; ind?: string; params?: Record<string, number>; line?: string; value?: number };
type Cond = { left: Operand; op: string; right: Operand };
type Rules = {
  symbol: string; interval: string; direction: "long" | "short";
  entry: { logic: "all" | "any"; conditions: Cond[] }; exit: { logic: "all" | "any"; conditions: Cond[] };
  stop_loss_pct?: number | null; take_profit_pct?: number | null;
  sizing: { mode: "pct_equity" | "fixed_qty"; value: number }; initial_capital: number;
};

const IND: Record<string, { params: Record<string, number>; lines?: string[] }> = {
  SMA: { params: { n: 20 } }, EMA: { params: { n: 50 } }, RSI: { params: { n: 14 } }, ATR: { params: { n: 14 } }, VWAP: { params: {} }, OBV: { params: {} },
  BB: { params: { n: 20, k: 2 }, lines: ["BB upper", "BB mid", "BB lower"] },
  MACD: { params: { fast: 12, slow: 26, signal: 9 }, lines: ["MACD", "Signal", "Hist"] },
  STOCH: { params: { k: 14, d: 3, smooth: 3 }, lines: ["%K", "%D"] },
  ADX: { params: { n: 14 }, lines: ["ADX", "+DI", "-DI"] },
};
const OPS = [[">", ">"], ["<", "<"], [">=", "≥"], ["<=", "≤"], ["crosses_above", "crosses above"], ["crosses_below", "crosses below"]];

const TEMPLATES: { name: string; rules: Partial<Rules> }[] = [
  { name: "Golden cross (50/200 SMA)", rules: {
    entry: { logic: "all", conditions: [{ left: { ind: "SMA", params: { n: 50 } }, op: "crosses_above", right: { ind: "SMA", params: { n: 200 } } }] },
    exit: { logic: "all", conditions: [{ left: { ind: "SMA", params: { n: 50 } }, op: "crosses_below", right: { ind: "SMA", params: { n: 200 } } }] } } },
  { name: "RSI mean reversion", rules: {
    entry: { logic: "all", conditions: [{ left: { ind: "RSI", params: { n: 14 } }, op: "crosses_above", right: { value: 30 } }] },
    exit: { logic: "any", conditions: [{ left: { ind: "RSI", params: { n: 14 } }, op: ">", right: { value: 70 } }] }, stop_loss_pct: 8 } },
  { name: "MACD crossover", rules: {
    entry: { logic: "all", conditions: [{ left: { ind: "MACD", line: "MACD" }, op: "crosses_above", right: { ind: "MACD", line: "Signal" } }] },
    exit: { logic: "all", conditions: [{ left: { ind: "MACD", line: "MACD" }, op: "crosses_below", right: { ind: "MACD", line: "Signal" } }] } } },
  { name: "Bollinger breakout", rules: {
    entry: { logic: "all", conditions: [{ left: { price: "close" }, op: "crosses_above", right: { ind: "BB", line: "BB upper" } }] },
    exit: { logic: "all", conditions: [{ left: { price: "close" }, op: "crosses_below", right: { ind: "BB", line: "BB mid" } }] }, stop_loss_pct: 5, take_profit_pct: 15 } },
];

const BLANK: Rules = { symbol: "SPY", interval: "1d", direction: "long", entry: { logic: "all", conditions: [] }, exit: { logic: "all", conditions: [] },
  stop_loss_pct: null, take_profit_pct: null, sizing: { mode: "pct_equity", value: 100 }, initial_capital: 100000 };

function OperandEditor({ o, onChange }: { o: Operand; onChange: (o: Operand) => void }) {
  const kind = o.ind ? "ind" : o.price ? "price" : "value";
  return (
    <span className="flex gap-1 items-center">
      <select className="inp !py-0.5" value={kind} onChange={(e) => onChange(e.target.value === "ind" ? { ind: "SMA", params: { n: 20 } } : e.target.value === "price" ? { price: "close" } : { value: 50 })}>
        <option value="price">Price</option><option value="ind">Indicator</option><option value="value">Number</option>
      </select>
      {kind === "price" && <select className="inp !py-0.5" value={o.price} onChange={(e) => onChange({ price: e.target.value })}>{["close", "open", "high", "low", "volume"].map((p) => <option key={p}>{p}</option>)}</select>}
      {kind === "value" && <input className="inp !py-0.5 w-16 num" value={o.value ?? ""} onChange={(e) => onChange({ value: Number(e.target.value) })} />}
      {kind === "ind" && <>
        <select className="inp !py-0.5" value={o.ind} onChange={(e) => onChange({ ind: e.target.value, params: { ...IND[e.target.value].params }, line: IND[e.target.value].lines?.[0] })}>
          {Object.keys(IND).map((k) => <option key={k}>{k}</option>)}</select>
        {Object.entries(o.params || IND[o.ind!].params).map(([k, v]) => (
          <input key={k} title={k} className="inp !py-0.5 w-11 num" value={v} onChange={(e) => onChange({ ...o, params: { ...(o.params || {}), [k]: Number(e.target.value) } })} />))}
        {IND[o.ind!].lines && <select className="inp !py-0.5" value={o.line} onChange={(e) => onChange({ ...o, line: e.target.value })}>{IND[o.ind!].lines!.map((l) => <option key={l}>{l}</option>)}</select>}
      </>}
    </span>
  );
}

function CondBlock({ title, block, onChange }: { title: string; block: Rules["entry"]; onChange: (b: Rules["entry"]) => void }) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-2"><span className="lbl">{title}: when</span>
        <select className="inp !py-0" value={block.logic} onChange={(e) => onChange({ ...block, logic: e.target.value as any })}><option value="all">all</option><option value="any">any</option></select>
        <span className="lbl">of these are true at a bar close</span></div>
      {block.conditions.map((c, i) => {
        const set = (p: Partial<Cond>) => onChange({ ...block, conditions: block.conditions.map((x, j) => (j === i ? { ...x, ...p } : x)) });
        return (
          <div key={i} className="flex flex-wrap items-center gap-1 border border-line p-1">
            <OperandEditor o={c.left} onChange={(left) => set({ left })} />
            <select className="inp !py-0.5" value={c.op} onChange={(e) => set({ op: e.target.value })}>{OPS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            <OperandEditor o={c.right} onChange={(right) => set({ right })} />
            <button className="ml-auto text-faint hover:text-down" onClick={() => onChange({ ...block, conditions: block.conditions.filter((_, j) => j !== i) })}>✕</button>
          </div>);
      })}
      <button className="btn !py-0.5" onClick={() => onChange({ ...block, conditions: [...block.conditions, { left: { ind: "RSI", params: { n: 14 } }, op: "<", right: { value: 30 } }] })}>+ condition</button>
    </div>
  );
}

export default function StrategyLab() {
  const { data: saved, reload } = usePoll<any[]>("/api/strategies", 0);
  const [rules, setRules] = useState<Rules>({ ...BLANK, ...(TEMPLATES[0].rules as Rules) });
  const [name, setName] = useState("Golden cross (50/200 SMA)");
  const [currentId, setCurrentId] = useState<number | null>(null);
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (p: Partial<Rules>) => setRules({ ...rules, ...p });

  const run = async () => {
    setBusy(true); setErr(null);
    try { setRes(await api("/api/backtest", { method: "POST", body: { rules, strategy_id: currentId } })); reload(); }
    catch (e: any) { setErr(e.message); setRes(null); } finally { setBusy(false); }
  };
  const save = async () => {
    const body = { name, rules };
    const s = currentId ? await api(`/api/strategies/${currentId}`, { method: "PUT", body }) : await api("/api/strategies", { method: "POST", body });
    setCurrentId(s.id); reload();
  };
  const st = res?.stats;

  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className="col-span-5" title="Strategy builder" bodyClass="overflow-auto max-h-[calc(100vh-130px)]"
        right={<select className="inp !py-0" value="" onChange={(e) => { const t = TEMPLATES[Number(e.target.value)]; setRules({ ...BLANK, ...t.rules, symbol: rules.symbol } as Rules); setName(t.name); setCurrentId(null); setRes(null); }}>
          <option value="">Templates…</option>{TEMPLATES.map((t, i) => <option key={i} value={i}>{t.name}</option>)}</select>}>
        <div className="p-3 space-y-3">
          <div className="grid grid-cols-4 gap-2">
            <label className="col-span-2"><div className="lbl mb-1">Name</div><input className="inp w-full" value={name} onChange={(e) => setName(e.target.value)} /></label>
            <label><div className="lbl mb-1">Symbol</div><input className="inp w-full num uppercase" value={rules.symbol} onChange={(e) => set({ symbol: e.target.value.toUpperCase() })} /></label>
            <label><div className="lbl mb-1">Bars</div><select className="inp w-full" value={rules.interval} onChange={(e) => set({ interval: e.target.value })}>{["1d", "1w", "1h", "4h"].map((i) => <option key={i}>{i}</option>)}</select></label>
            <label><div className="lbl mb-1">Direction</div><select className="inp w-full" value={rules.direction} onChange={(e) => set({ direction: e.target.value as any })}><option value="long">Long</option><option value="short">Short</option></select></label>
            <label><div className="lbl mb-1">Stop-loss %</div><input className="inp w-full num" value={rules.stop_loss_pct ?? ""} placeholder="none" onChange={(e) => set({ stop_loss_pct: e.target.value ? Number(e.target.value) : null })} /></label>
            <label><div className="lbl mb-1">Take-profit %</div><input className="inp w-full num" value={rules.take_profit_pct ?? ""} placeholder="none" onChange={(e) => set({ take_profit_pct: e.target.value ? Number(e.target.value) : null })} /></label>
            <label><div className="lbl mb-1">Capital $</div><input className="inp w-full num" value={rules.initial_capital} onChange={(e) => set({ initial_capital: Number(e.target.value) })} /></label>
            <label className="col-span-2"><div className="lbl mb-1">Position size</div>
              <span className="flex gap-1"><select className="inp" value={rules.sizing.mode} onChange={(e) => set({ sizing: { ...rules.sizing, mode: e.target.value as any } })}>
                <option value="pct_equity">% of equity</option><option value="fixed_qty">Fixed quantity</option></select>
                <input className="inp w-20 num" value={rules.sizing.value} onChange={(e) => set({ sizing: { ...rules.sizing, value: Number(e.target.value) } })} /></span></label>
          </div>
          <CondBlock title="Entry" block={rules.entry} onChange={(entry) => set({ entry })} />
          <CondBlock title="Exit" block={rules.exit} onChange={(exit) => set({ exit })} />
          <div className="flex gap-2">
            <button className="btn !bg-acc/20 !border-acc/60" disabled={busy} onClick={run}>{busy ? "Running…" : "Run backtest"}</button>
            <button className="btn" onClick={save}>{currentId ? "Save changes" : "Save strategy"}</button>
            {currentId && <button className="btn" onClick={() => { setCurrentId(null); setName(name + " (copy)"); }}>Save as new</button>}
          </div>
          {err && <div className="text-down">{err}</div>}
        </div>
      </Panel>

      <div className="col-span-7 flex flex-col gap-2">
        {!res ? <Panel title="Results"><Empty>Build or pick a strategy and run a backtest. It uses real price history from the data provider.</Empty></Panel> : <>
          <Panel title={`Results · ${res.data.symbol} ${res.data.interval} · ${res.data.bars} bars`} right={<span className="text-faint">{new Date(res.data.from * 1000).toLocaleDateString()} – {new Date(res.data.to * 1000).toLocaleDateString()} · {res.data.source}</span>}>
            <div className="grid grid-cols-6 border-b border-line">
              <Stat label="Total return" value={pct(st.total_return_pct)} cls={tone(st.total_return_pct)} sub={`B&H ${pct(st.buy_hold_return_pct)}`} />
              <Stat label="CAGR" value={pct(st.cagr_pct)} cls={tone(st.cagr_pct)} />
              <Stat label="Max drawdown" value={pct(st.max_drawdown_pct)} cls="text-down" />
              <Stat label="Sharpe / Sortino" value={`${st.sharpe?.toFixed(2) ?? "—"} / ${st.sortino?.toFixed(2) ?? "—"}`} />
              <Stat label="Final equity" value={money(st.final_equity)} />
              <Stat label="In market" value={pct(st.time_in_market_pct, false)} />
            </div>
            <div className="grid grid-cols-6">
              <Stat label="Trades" value={st.trades} />
              <Stat label="Win rate" value={pct(st.win_rate, false)} />
              <Stat label="Profit factor" value={st.profit_factor?.toFixed(2) ?? "—"} />
              <Stat label="Expectancy" value={money(st.expectancy, true)} cls={tone(st.expectancy)} />
              <Stat label="Avg win / loss" value={`${money(st.avg_win)} / ${money(st.avg_loss)}`} />
              <Stat label="Streaks W/L" value={`${st.max_consecutive_wins ?? 0} / ${st.max_consecutive_losses ?? 0}`} />
            </div>
          </Panel>
          <Panel title="Equity curve and drawdown">
            <MiniChart area series={[{ name: "Equity", color: "#3d8bfd", data: res.equity_curve }]} height={200} />
            <MiniChart pct series={[{ name: "Drawdown", color: "#ea3943", data: res.drawdown }]} height={110} />
          </Panel>
          <Panel title={`Trades (${res.trades.length})`} bodyClass="overflow-auto max-h-[240px]">
            <table className="tbl"><thead><tr><th>Entry</th><th>Exit</th><th>Dir</th><th>Qty</th><th>Entry px</th><th>Exit px</th><th>Reason</th><th>Net P&L</th></tr></thead>
              <tbody>{res.trades.map((t: any, i: number) => <tr key={i}><td className="num">{new Date(t.entry_time * 1000).toLocaleDateString()}</td><td className="num">{new Date(t.exit_time * 1000).toLocaleDateString()}</td>
                <td>{t.direction}</td><td className="num">{t.qty}</td><td className="num">{px(t.entry_price)}</td><td className="num">{px(t.exit_price)}</td><td className="text-dim">{t.exit_reason}</td>
                <td className={`num ${tone(t.pnl)}`}>{money(t.pnl, true)}</td></tr>)}
                {res.open_position && <tr><td className="num">{new Date(res.open_position.entry_time * 1000).toLocaleDateString()}</td><td className="text-warn">open</td><td>{res.open_position.direction}</td>
                  <td className="num">{res.open_position.qty}</td><td className="num">{px(res.open_position.entry_price)}</td><td className="num">{px(res.open_position.mark)}</td><td className="text-dim">marked at last close</td>
                  <td className={`num ${tone(res.open_position.unrealized)}`}>{money(res.open_position.unrealized, true)}</td></tr>}</tbody></table>
          </Panel>
          <Panel title="Assumptions"><ul className="p-3 text-faint text-[11px] space-y-0.5">{res.assumptions.map((a: string) => <li key={a}>· {a}</li>)}</ul></Panel>
        </>}
        <Panel title="Saved strategies" bodyClass="overflow-auto max-h-[220px]">
          {!saved?.length ? <Empty>None saved yet.</Empty> : (
            <table className="tbl"><thead><tr><th>Name</th><th>Symbol</th><th>Return</th><th>Max DD</th><th>Sharpe</th><th>Trades</th><th>Win %</th><th /></tr></thead>
              <tbody>{saved.map((s) => (
                <tr key={s.id} className={s.id === currentId ? "bg-navy/50" : ""}>
                  <td><button className="hover:text-acc" onClick={() => { setRules({ ...BLANK, ...s.rules }); setName(s.name); setCurrentId(s.id); setRes(null); }}>{s.name}</button></td>
                  <td className="num">{s.rules.symbol} {s.rules.interval}</td>
                  <td className={`num ${tone(s.last_stats?.total_return_pct)}`}>{pct(s.last_stats?.total_return_pct)}</td>
                  <td className="num text-down">{pct(s.last_stats?.max_drawdown_pct)}</td>
                  <td className="num">{s.last_stats?.sharpe?.toFixed(2) ?? "—"}</td><td className="num">{s.last_stats?.trades ?? "—"}</td>
                  <td className="num">{pct(s.last_stats?.win_rate, false)}</td>
                  <td><button className="text-faint hover:text-down" onClick={async () => { if (confirm(`Delete ${s.name}?`)) { await api(`/api/strategies/${s.id}`, { method: "DELETE" }); if (s.id === currentId) setCurrentId(null); reload(); } }}>✕</button></td>
                </tr>))}</tbody></table>)}
          <div className="px-3 py-1.5 text-faint text-[10.5px]">Compare: each row shows its latest backtest. Run a saved strategy to update it.</div>
        </Panel>
      </div>
    </div>
  );
}
