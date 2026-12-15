"use client";

import { useState } from "react";
import { usePoll } from "@/lib/hooks";
import { dt, money, pct, tone } from "@/lib/format";
import MiniChart from "@/components/MiniChart";
import { StatusPill } from "@/components/Algo";
import { Empty, Panel, Stat } from "@/components/ui";

export default function Performance() {
  const { data } = usePoll<any>("/api/algo/performance", 30000);
  const [sel, setSel] = useState<number | null>(null);
  const cur = data?.algos.find((a: any) => a.algo_id === sel) || data?.algos[0];
  const c = data?.combined;
  return (
    <div className="p-2 space-y-2">
      <Panel title="All algorithms combined" right={<span className="text-faint">{data?.note}</span>}>
        {!c ? <Empty>Loading…</Empty> : (
          <div className="grid grid-cols-6">
            <Stat label="Closed trades" value={c.trades} />
            <Stat label="Win rate" value={pct(c.win_rate, false)} />
            <Stat label="Profit factor" value={c.profit_factor?.toFixed(2) ?? "—"} />
            <Stat label="Expectancy" value={money(c.expectancy, true)} cls={tone(c.expectancy)} />
            <Stat label="Net realised" value={money(c.net_pnl, true)} cls={tone(c.net_pnl)} />
            <Stat label="Streaks W / L" value={`${c.max_consecutive_wins ?? 0} / ${c.max_consecutive_losses ?? 0}`} />
          </div>)}
      </Panel>
      <Panel title="By algorithm" bodyClass="overflow-auto">
        {!data?.algos.length ? <Empty>No algorithms yet.</Empty> : (
          <table className="tbl"><thead><tr><th>Algorithm</th><th>Status</th><th>Realised</th><th>Unrealised</th><th>Total</th><th>Costs paid</th><th>Trades</th><th>Win %</th><th>Profit factor</th><th>Avg win / loss</th></tr></thead>
            <tbody>{data.algos.map((a: any) => (
              <tr key={a.algo_id} onClick={() => setSel(a.algo_id)} className={`cursor-pointer ${cur?.algo_id === a.algo_id ? "bg-navy/50" : ""}`}>
                <td>{a.algo}</td><td><StatusPill s={a.status} /></td>
                <td className={`num ${tone(a.realized_pnl)}`}>{money(a.realized_pnl, true)}</td><td className={`num ${tone(a.unrealized_pnl)}`}>{money(a.unrealized_pnl, true)}</td>
                <td className={`num ${tone(a.total_pnl)}`}>{money(a.total_pnl, true)}</td><td className="num text-dim">{money(a.costs_paid)}</td>
                <td className="num">{a.stats.trades}</td><td className="num">{pct(a.stats.win_rate, false)}</td><td className="num">{a.stats.profit_factor?.toFixed(2) ?? "—"}</td>
                <td className="num">{money(a.stats.avg_win)} / {money(a.stats.avg_loss)}</td></tr>))}</tbody></table>)}
      </Panel>
      {cur && <div className="grid grid-cols-12 gap-2">
        <Panel className="col-span-8" title={`${cur.algo}: cumulative realised P&L (USD)`}>
          {cur.curve.length < 2 ? <Empty>Needs at least two closed trades.</Empty> : <MiniChart area height={220} series={[{ name: "Realised", color: "#86a9d9", data: cur.curve }]} />}
        </Panel>
        <Panel className="col-span-4" title="P&L by instrument">
          {!Object.keys(cur.by_symbol).length ? <Empty>No closed trades.</Empty> : (
            <table className="tbl"><tbody>{Object.entries(cur.by_symbol).sort((a: any, b: any) => b[1] - a[1]).map(([s, v]: any) =>
              <tr key={s}><td className="num">{s}</td><td className={`num ${tone(v)}`}>{money(v, true)}</td></tr>)}</tbody></table>)}
        </Panel>
        <Panel className="col-span-12" title="Closed trades" bodyClass="overflow-auto max-h-[300px]">
          {!cur.closed_trades.length ? <Empty>No closed trades yet.</Empty> : (
            <table className="tbl"><thead><tr><th>Exit</th><th>Symbol</th><th>Dir</th><th>Qty</th><th>Entry (USD)</th><th>Exit (USD)</th><th>Net P&L (USD)</th></tr></thead>
              <tbody>{cur.closed_trades.map((l: any, i: number) => <tr key={i}><td className="num text-dim">{dt(l.exit_time)}</td><td className="num">{l.symbol}</td><td>{l.direction}</td>
                <td className="num">{l.qty}</td><td className="num">{money(l.entry_usd)}</td><td className="num">{money(l.exit_usd)}</td><td className={`num ${tone(l.pnl)}`}>{money(l.pnl, true)}</td></tr>)}</tbody></table>)}
        </Panel>
      </div>}
    </div>
  );
}
