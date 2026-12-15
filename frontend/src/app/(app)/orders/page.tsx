"use client";

import { useState } from "react";
import { usePoll } from "@/lib/hooks";
import { dt, money, px, qty, tone } from "@/lib/format";
import type { Order } from "@/lib/types";
import { OrdersTable } from "@/components/Trading";
import { Empty, Panel } from "@/components/ui";

const TABS = [["orders", "Orders"], ["fills", "Executions"], ["closed", "Closed trades"], ["ledger", "Cash ledger"], ["audit", "Audit trail"]] as const;

export default function Orders() {
  const [tab, setTab] = useState<string>("orders");
  const [src, setSrc] = useState("all");
  const path = { orders: `/api/orders?limit=500&source=${src}`, fills: "/api/executions", closed: "/api/closed-positions", ledger: "/api/transactions", audit: "/api/audit" }[tab]!;
  const { data, reload } = usePoll<any[]>(path, 10000);
  return (
    <div className="p-2">
      <Panel title={<span className="flex -my-1.5">{TABS.map(([k, l]) => <button key={k} className="tab" data-on={tab === k} onClick={() => setTab(k)}>{l}</button>)}</span>}
        right={<span className="flex items-center gap-2">{tab === "orders" && <select className="inp !py-0" value={src} onChange={(e) => setSrc(e.target.value)}>
          <option value="all">All sources</option><option value="MANUAL">Manual only</option><option value="ALGO">Algorithm only</option></select>}
          <span className="text-faint">every simulated action is recorded and persisted</span></span>} bodyClass="overflow-auto">
        {tab === "orders" && <OrdersTable orders={data as Order[] | null} onAction={reload} />}
        {tab !== "orders" && !data && <Empty>Loading…</Empty>}
        {tab !== "orders" && data && !data.length && <Empty>Nothing yet.</Empty>}
        {tab === "fills" && !!data?.length && (
          <table className="tbl"><thead><tr><th>Time</th><th>Order</th><th>Symbol</th><th>Side</th><th>Qty</th><th>Price</th><th>Commission</th><th>Tax</th><th>FX fee</th><th>Slippage cost</th><th>Realised (USD)</th><th>Quote used</th></tr></thead>
            <tbody>{data.map((e) => (
              <tr key={e.id}><td className="num text-dim">{dt(e.time)}</td><td className="num text-dim">#{e.order_id}</td><td className="num font-semibold">{e.symbol}</td>
                <td className={e.side === "BUY" ? "text-up" : "text-down"}>{e.side}</td><td className="num">{qty(e.quantity)}</td><td className="num">{px(e.price)}{e.currency && e.currency !== "USD" ? <span className="text-faint text-[10.5px] ml-1">{e.currency}</span> : null}</td>
                <td className="num">{money(e.commission)}</td><td className="num text-dim">{e.taxes ? money(e.taxes) : "—"}</td><td className="num text-dim">{e.fx_fee ? money(e.fx_fee) : "—"}</td><td className="num text-dim">{money(e.slippage_cost)}</td>
                <td className={`num ${tone(e.realized_pnl)}`}>{e.realized_pnl ? money(e.realized_pnl, true) : "—"}</td>
                <td className="text-faint text-[11.5px]" title={JSON.stringify(e.quote)}>{e.quote.status} · bid {Number(e.quote.bid).toFixed(2)} / ask {Number(e.quote.ask).toFixed(2)}{e.quote.spread_modelled ? " (modelled)" : ""} · {Number(e.quote.slippage_bps).toFixed(1)} bps slippage</td></tr>))}
            </tbody></table>)}
        {tab === "closed" && !!data?.length && (
          <table className="tbl"><thead><tr><th>Exit time</th><th>Symbol</th><th>Direction</th><th>Qty</th><th>Entry</th><th>Exit</th><th>Gross</th><th>Costs</th><th>Net</th><th>Held</th><th>Strategy</th></tr></thead>
            <tbody>{data.map((c) => (
              <tr key={c.id}><td className="num text-dim">{dt(c.exit_time)}</td><td className="num font-semibold">{c.symbol}</td><td className={c.direction === "LONG" ? "text-up" : "text-down"}>{c.direction}</td>
                <td className="num">{qty(c.quantity)}</td><td className="num">{px(c.entry_price)}</td><td className="num">{px(c.exit_price)}</td>
                <td className={`num ${tone(c.gross_pnl)}`}>{money(c.gross_pnl, true)}</td><td className="num text-dim">{money(c.commissions)}</td>
                <td className={`num ${tone(c.net_pnl)}`}>{money(c.net_pnl, true)}</td>
                <td className="num text-dim">{held(c.entry_time, c.exit_time)}</td><td className="text-dim">{c.strategy || "—"}</td></tr>))}
            </tbody></table>)}
        {tab === "ledger" && !!data?.length && (
          <table className="tbl"><thead><tr><th>Time</th><th>Type</th><th>Description</th><th>Amount</th><th>Balance</th></tr></thead>
            <tbody>{data.map((t) => (
              <tr key={t.id}><td className="num text-dim">{dt(t.time)}</td><td>{t.type}</td><td className="!text-left text-dim">{t.description}</td>
                <td className={`num ${tone(t.amount)}`}>{money(t.amount, true)}</td><td className="num">{money(t.balance_after)}</td></tr>))}
            </tbody></table>)}
        {tab === "audit" && !!data?.length && (
          <table className="tbl"><thead><tr><th>Time</th><th>Entity</th><th>Action</th><th className="!text-left">Detail</th></tr></thead>
            <tbody>{data.map((a) => (
              <tr key={a.id}><td className="num text-dim">{dt(a.time)}</td><td className="num">{a.entity} #{a.entity_id}</td><td>{a.action}</td>
                <td className="!text-left text-faint text-[11.5px] max-w-[700px] truncate" title={JSON.stringify(a.payload)}>{JSON.stringify(a.payload)}</td></tr>))}
            </tbody></table>)}
      </Panel>
    </div>
  );
}

function held(a: string, b: string) {
  const s = (new Date(b).getTime() - new Date(a).getTime()) / 1000;
  if (s < 3600) return `${Math.round(s / 60)}m`;
  if (s < 86400) return `${(s / 3600).toFixed(1)}h`;
  return `${(s / 86400).toFixed(1)}d`;
}
