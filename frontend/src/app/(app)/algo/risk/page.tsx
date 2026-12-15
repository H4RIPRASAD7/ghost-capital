"use client";

import Link from "next/link";
import { usePoll } from "@/lib/hooks";
import { money, pct, tone } from "@/lib/format";
import { KillSwitch, StatusPill } from "@/components/Algo";
import { Empty, Panel, Stat } from "@/components/ui";

export default function AlgoRisk() {
  const { data, reload } = usePoll<any[]>("/api/algo/risk", 15000);
  return (
    <div className="p-2 space-y-2">
      {!data ? <Panel title="Risk management"><Empty>Loading…</Empty></Panel> : data.map((acct) => (
        <div key={acct.account_id} className="space-y-2">
          {acct.breaches.length > 0 && <div className="panel border-warn/60 p-2">{acct.breaches.map((b: any) => <div key={b.message} className="text-warn">⚠ {b.message}: algorithms will not open new positions until this clears.</div>)}</div>}
          <Panel title={`Paper account #${acct.account_id}: shared by manual and algorithmic trading`} right={<KillSwitch onDone={reload} />}>
            <div className="grid grid-cols-5">
              <Stat label="Equity" value={money(acct.equity)} />
              <Stat label="Gross exposure" value={money(acct.gross_exposure)} sub={acct.equity ? pct(acct.gross_exposure / acct.equity * 100, false) + " of equity" : ""} />
              <Stat label="Algo exposure" value={money(acct.algo_exposure)} />
              <Stat label="Manual exposure" value={money(acct.manual_exposure)} />
              <Stat label="Limit breaches" value={acct.breaches.length} cls={acct.breaches.length ? "text-warn" : "text-up"} />
            </div>
          </Panel>
          <div className="grid grid-cols-3 gap-2">
            <Panel title="Portfolio-wide limits" right={<Link className="text-acc" href="/risk">Edit →</Link>}>
              <table className="tbl"><tbody>
                <tr><td>Max single position</td><td className="num">{pct(acct.limits.max_position_pct * 100, false)}</td></tr>
                <tr><td>Max gross exposure</td><td className="num">{pct(acct.limits.max_gross_exposure_pct * 100, false)}</td></tr>
                <tr><td>Max daily loss</td><td className="num">{pct(acct.limits.max_daily_loss_pct * 100, false)}</td></tr>
                <tr><td>Max drawdown</td><td className="num">{pct(acct.limits.max_drawdown_pct * 100, false)}</td></tr>
                <tr><td>Max open positions</td><td className="num">{acct.limits.max_open_positions}</td></tr>
              </tbody></table>
              <p className="px-3 py-2 text-faint text-[12px]">For your manual orders these limits warn. For algorithms they <b>block</b> new entries.</p>
            </Panel>
            <Panel className="col-span-2" title="Per-algorithm risk" bodyClass="overflow-auto">
              {!acct.algos.length ? <Empty>No algorithms on this account.</Empty> : (
                <table className="tbl"><thead><tr><th>Algorithm</th><th>Status</th><th>Risk/trade</th><th>Stop</th><th>Max order</th><th>Max pos.</th><th>Exposure</th><th>Today</th><th>Daily limit</th><th>Overlap</th></tr></thead>
                  <tbody>{acct.algos.map((a: any) => (
                    <tr key={a.algo_id}><td><Link className="hover:text-acc" href={`/algo/builder?id=${a.algo_id}`}>{a.algo}</Link></td><td><StatusPill s={a.status} /></td>
                      <td className="num">{a.risk.risk_per_trade_pct}%</td><td className="num">{a.risk.stop_value}{a.risk.stop_type === "atr" ? "×ATR" : "%"}</td>
                      <td className="num">{a.risk.max_order_pct}%</td><td className="num">{a.risk.max_positions}</td>
                      <td className="num">{money(a.exposure_usd)} <span className="text-faint">({pct(a.exposure_pct, false)})</span></td>
                      <td className={`num ${tone(a.today_pnl)}`}>{money(a.today_pnl, true)}</td>
                      <td className="num text-dim">-{money(a.daily_loss_limit_usd)}</td><td>{a.risk.allow_manual_overlap ? <span className="text-warn">allowed</span> : "off"}</td></tr>))}</tbody></table>)}
            </Panel>
          </div>
        </div>))}
      <Panel title="Safeguards built into every algorithm">
        <ul className="p-3 text-dim text-[12.5px] grid grid-cols-2 gap-x-6 gap-y-1">
          <li>· Each signal is stored with a unique key, so the same bar can never place two orders.</li>
          <li>· Only one working order per algorithm per symbol.</li>
          <li>· Every entry carries a protective stop-loss (and target, if set) in the same order.</li>
          <li>· Daily loss limit pauses the algorithm and cancels its working orders.</li>
          <li>· No trading on stale prices, closed markets or missing exchange rates.</li>
          <li>· After a restart, algorithms come back paused, never running.</li>
          <li>· Your manual positions are never closed by an algorithm or the kill switch.</li>
          <li>· 1m/5m bars are blocked for live algorithms because free data is delayed.</li>
        </ul>
      </Panel>
    </div>
  );
}
