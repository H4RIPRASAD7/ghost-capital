"use client";

import Link from "next/link";
import { usePoll } from "@/lib/hooks";
import { ago, money, qty, tone } from "@/lib/format";
import { localPx } from "@/lib/ccy";
import { OrdersTable } from "@/components/Trading";
import { LiveBanner } from "@/components/Algo";
import { Empty, Panel } from "@/components/ui";

export default function Positions() {
  const { data, reload } = usePoll<any[]>("/api/algo/positions", 10000);
  const { data: orders, reload: ro } = usePoll<any[]>("/api/orders?status=open&source=ALGO", 10000);
  return (
    <div className="p-2 space-y-2">
      <LiveBanner />
      <Panel title="Positions opened by algorithms" right={<Link href="/portfolio" className="text-acc">Full portfolio →</Link>} bodyClass="overflow-auto">
        {!data ? <Empty>Loading…</Empty> : !data.length ? <Empty>No algorithm positions open.</Empty> : (
          <table className="tbl"><thead><tr><th>Algorithm</th><th>Symbol</th><th>Side</th><th>Qty</th><th>Cost / unit (USD)</th><th>Mark</th><th>Value (USD)</th><th>Unrealised (USD)</th><th>Stop / target</th><th>Opened</th><th>In account</th></tr></thead>
            <tbody>{data.map((p) => {
              const stop = p.protective_orders.find((o: any) => o.order_type === "STOP"), tgt = p.protective_orders.find((o: any) => o.order_type === "LIMIT");
              return (
                <tr key={`${p.algo_id}-${p.symbol}`}>
                  <td>{p.algo}</td><td><Link href={`/terminal?symbol=${p.symbol}`} className="num font-semibold hover:text-acc">{p.symbol}</Link></td>
                  <td className={p.direction === "LONG" ? "text-up" : "text-down"}>{p.direction}</td><td className="num">{qty(p.quantity)}</td>
                  <td className="num">{money(p.cost_usd_per_unit)}</td><td className="num">{localPx(p.mark, p.currency)}</td>
                  <td className="num">{money(p.market_value_usd)}</td><td className={`num ${tone(p.unrealized_usd)}`}>{money(p.unrealized_usd, true)}</td>
                  <td className="num text-dim">{stop ? localPx(stop.stop_price, p.currency) : "—"} / {tgt ? localPx(tgt.limit_price, p.currency) : "—"}</td>
                  <td className="num text-faint">{p.opened_at ? ago(p.opened_at) : "—"}</td>
                  <td className="num text-dim" title="total position in your account, algo + manual">{qty(p.account_position_qty)}</td>
                </tr>);
            })}</tbody></table>)}
      </Panel>
      <Panel title="Working algorithm orders (entries and protective stops/targets)" bodyClass="overflow-auto">
        <OrdersTable orders={orders} onAction={() => { reload(); ro(); }} />
      </Panel>
    </div>
  );
}
