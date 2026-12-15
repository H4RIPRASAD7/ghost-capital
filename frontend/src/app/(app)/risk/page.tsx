"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { money, pct, tone } from "@/lib/format";
import MiniChart from "@/components/MiniChart";
import { Empty, Panel, Stat } from "@/components/ui";

const LIMITS: [string, string, boolean][] = [
  ["max_position_pct", "Max single position (% of equity)", true],
  ["max_gross_exposure_pct", "Max gross exposure (% of equity)", true],
  ["max_daily_loss_pct", "Max daily loss (%)", true],
  ["max_drawdown_pct", "Max drawdown from peak (%)", true],
  ["max_open_positions", "Max open positions", false],
];

export default function Risk() {
  const [rf, setRf] = useState(0);
  const { data: r, reload } = usePoll<any>(`/api/risk/summary?rf=${rf / 100}`, 30000);
  const [vals, setVals] = useState<Record<string, string>>({});
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    if (r?.limits) setVals(Object.fromEntries(LIMITS.map(([k, , isPct]) => [k, r.limits[k] == null ? "" : String(isPct ? +(r.limits[k] * 100).toFixed(2) : r.limits[k])])));
  }, [r?.limits]); // eslint-disable-line react-hooks/exhaustive-deps

  const saveLimits = async () => {
    const body: Record<string, number> = {};
    LIMITS.forEach(([k, , isPct]) => { if (vals[k] !== "") body[k] = isPct ? Number(vals[k]) / 100 : Number(vals[k]); });
    try { await api("/api/risk/limits", { method: "PUT", body }); setMsg("Saved."); reload(); } catch (e: any) { setMsg(e.message); }
  };
  if (!r) return <div className="p-2"><Panel title="Risk analytics"><Empty>Loading…</Empty></Panel></div>;
  const p = r.performance, t = r.trades, v95 = r.var?.var95, v99 = r.var?.var99;

  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      {r.warnings.length > 0 && (
        <div className="col-span-12 panel border-warn/60 p-2 space-y-0.5">
          {r.warnings.map((w: any) => <div key={w.message} className="text-warn">⚠ Risk limit: {w.message}</div>)}
        </div>)}
      <Panel className="col-span-12" title="Performance (from daily equity)" right={<span className="flex items-center gap-1 text-faint">risk-free rate
        <input className="inp !py-0 w-12 num" defaultValue={rf} onKeyDown={(e) => e.key === "Enter" && setRf(Number((e.target as HTMLInputElement).value))} />%</span>}>
        <div className="grid grid-cols-6">
          <Stat label="Sharpe ratio" value={p.sharpe?.toFixed(2) ?? "—"} />
          <Stat label="Sortino ratio" value={p.sortino?.toFixed(2) ?? "—"} />
          <Stat label="Volatility (ann.)" value={pct(p.volatility_pct, false)} />
          <Stat label="Max drawdown" value={pct(p.max_drawdown_pct)} cls="text-down" />
          <Stat label="Current drawdown" value={pct(p.current_drawdown_pct)} cls={tone(p.current_drawdown_pct)} />
          <Stat label="Days of history" value={p.days} />
        </div>
        {p.days < 10 && <div className="px-3 py-1.5 text-faint text-[12px] border-t border-line">{p.note} Ratios need more history to mean much.</div>}
      </Panel>
      <Panel className="col-span-8" title="Equity and drawdown">
        {r.equity.length < 2 ? <Empty>Not enough equity history yet.</Empty> : <>
          <MiniChart area series={[{ name: "Equity", color: "#86a9d9", data: r.equity }]} height={180} />
          <MiniChart pct series={[{ name: "Drawdown", color: "#ea3943", data: r.drawdown }]} height={100} /></>}
      </Panel>
      <Panel className="col-span-4" title="Value at Risk (1 day)" right={<span className="text-faint">current holdings</span>}>
        {!v95?.historical_var ? <Empty>{r.exposure.length ? "Not enough overlapping price history." : "No open positions."}</Empty> : (
          <div className="p-3 space-y-2 num">
            <table className="tbl"><thead><tr><th></th><th>95%</th><th>99%</th></tr></thead><tbody>
              <tr><td>Historical VaR</td><td>{money(v95.historical_var)}</td><td>{money(v99.historical_var)}</td></tr>
              <tr><td>Parametric VaR</td><td>{money(v95.parametric_var)}</td><td>{money(v99.parametric_var)}</td></tr>
              <tr><td>Expected shortfall</td><td>{money(v95.expected_shortfall)}</td><td>{money(v99.expected_shortfall)}</td></tr>
            </tbody></table>
            <div className="text-[12px]"><span className="text-dim">Portfolio volatility (ann.): </span>{pct(r.var.portfolio_vol_pct, false)}</div>
            <div className="text-faint text-[11.5px] font-sans">{r.var.method} {v95.observations} days.{r.var.missing_history?.length ? ` No history for: ${r.var.missing_history.join(", ")}.` : ""}</div>
          </div>)}
      </Panel>
      <Panel className="col-span-5" title="Trade statistics" right={<span className="text-faint">closed trades, net of costs</span>}>
        {!t.trades ? <Empty>No closed trades yet.</Empty> : (
          <div className="grid grid-cols-3">
            <Stat label="Trades" value={t.trades} sub={`${t.wins}W / ${t.losses}L`} />
            <Stat label="Win rate" value={pct(t.win_rate, false)} />
            <Stat label="Profit factor" value={t.profit_factor?.toFixed(2) ?? "—"} />
            <Stat label="Avg win" value={money(t.avg_win)} cls="text-up" />
            <Stat label="Avg loss" value={money(t.avg_loss)} cls="text-down" />
            <Stat label="Risk/reward (payoff)" value={t.payoff_ratio?.toFixed(2) ?? "—"} />
            <Stat label="Expectancy / trade" value={money(t.expectancy, true)} cls={tone(t.expectancy)} />
            <Stat label="Largest win / loss" value={`${money(t.largest_win)} / ${money(t.largest_loss)}`} />
            <Stat label="Streaks W / L" value={`${t.max_consecutive_wins} / ${t.max_consecutive_losses}`} />
          </div>)}
      </Panel>
      <Panel className="col-span-4" title="Exposure by instrument">
        {!r.exposure.length ? <Empty>No open positions.</Empty> : (
          <div className="p-2 space-y-1.5">{r.exposure.sort((a: any, b: any) => Math.abs(b.market_value) - Math.abs(a.market_value)).map((e: any) => (
            <div key={e.symbol} className="flex items-center gap-2">
              <span className="num w-20">{e.symbol}</span>
              <div className="flex-1 h-2.5 bg-panel2"><div className={e.direction === "LONG" ? "h-2.5 bg-up" : "h-2.5 bg-down"} style={{ width: `${Math.min(Math.abs(e.pct_of_equity || 0), 100)}%` }} /></div>
              <span className="num w-14 text-right">{pct(e.pct_of_equity, false)}</span>
              <span className="num w-24 text-right text-dim">{money(e.market_value)}</span>
            </div>))}</div>)}
      </Panel>
      <Panel className="col-span-3" title="Risk limits" right={<span className="text-faint">warn, not block</span>}>
        <div className="p-2 space-y-1.5">
          {LIMITS.map(([k, l]) => (
            <label key={k} className="flex items-center justify-between gap-2"><span className="text-dim text-[12px]">{l}</span>
              <input className="inp !py-0.5 w-16 num text-right" value={vals[k] ?? ""} onChange={(e) => setVals({ ...vals, [k]: e.target.value })} /></label>))}
          <button className="btn" onClick={saveLimits}>Save limits</button>{msg && <span className="ml-2 text-dim">{msg}</span>}
        </div>
      </Panel>
    </div>
  );
}
