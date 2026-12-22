"use client";

import Link from "next/link";
import { usePoll } from "@/lib/hooks";
import { api } from "@/lib/api";
import { cmoney, useDisplayCcy } from "@/lib/ccy";
import { ago, arrow, pct, qty, rowTone, tone } from "@/lib/format";
import type { Order, PositionRow, Summary } from "@/lib/types";
import type { AlgoT } from "@/components/Algo";
import { FoldCard, Hint, SCard, localMoney, plainReason, useNames } from "@/components/Simple";
import Icon, { IconTile } from "@/components/Icon";
import Sparkline from "@/components/Sparkline";
import { Skeleton } from "@/components/ui";

export default function SimpleHome() {
  const { data: s } = usePoll<Summary>("/api/account/summary", 15000);
  const { data: open, reload: reloadOpen } = usePoll<Order[]>("/api/orders?status=open&limit=100", 15000);
  const { data: recent } = usePoll<Order[]>("/api/orders?status=closed&limit=10", 15000);
  const { data: algos } = usePoll<AlgoT[]>("/api/algo/algos", 30000);
  const names = useNames();
  const [ccy] = useDisplayCcy();
  const m = (v: number | null | undefined, sign = false) => cmoney(v, ccy, s?.fx, sign);
  const running = algos?.filter((a) => a.status === "RUNNING") || [];
  const waiting = open?.filter((o) => !o.parent_id && o.source !== "ALGO") || [];
  const safety = open?.filter((o) => o.parent_id || o.source === "ALGO") || [];

  return (
    <div className="space-y-5">
      <SCard>
        {!s ? <Skeleton rows={2} big /> : (
          <div className="flex flex-wrap items-end gap-x-10 gap-y-4">
            <div>
              <div className="text-dim text-[13px]">Everything you have right now</div>
              <div className="num text-[38px] font-semibold leading-tight">{m(s.equity)}</div>
              <div className="text-[14px] mt-1">
                You started with {m(s.starting_cash)}.{" "}
                {Math.abs(s.total_pnl) < 0.005 ? <span className="text-dim">You're exactly even so far.</span>
                  : <span className={tone(s.total_pnl)}>{arrow(s.total_pnl)}You're {s.total_pnl > 0 ? "up" : "down"} {m(Math.abs(s.total_pnl))} ({pct(s.total_return_pct)}) overall.</span>}
              </div>
            </div>
            <div className="flex gap-8 ml-auto">
              <Tile label="Cash ready to spend" value={m(s.buying_power)} />
              <Tile label="Invested in companies & crypto" value={m(s.long_value)} />
              <Tile label="Today" value={s.daily_pnl === null ? "—" : arrow(s.daily_pnl) + m(Math.abs(s.daily_pnl))} cls={tone(s.daily_pnl)} />
            </div>
          </div>
        )}
      </SCard>

      <div className="grid grid-cols-3 gap-5">
        <SCard className="col-span-2" title="What you own" right={<Link href="/simple/trade" className="s-btn s-pri !py-1.5 !text-[13px]">+ Buy something</Link>}>
          {s && !s.positions.length && (
            <div className="py-6 text-center space-y-2">
              <div className="flex justify-center"><IconTile name="briefcase" size={22} tone="dim" /></div>
              <Hint>You don't own anything yet. Go to <Link href="/simple/trade" className="text-acc">Buy & Sell</Link> to buy your first shares, or start a <Link href="/simple/robots" className="text-acc">robot</Link> to do it for you.</Hint>
            </div>
          )}
          <div className="space-y-2.5">
            {s?.positions.map((p) => <Holding key={p.symbol} p={p} name={names[p.symbol] || p.name} m={m} />)}
          </div>
        </SCard>

        <SCard title="Robots" right={<Link href="/simple/robots" className="text-acc text-[13px]">Manage →</Link>}>
          {!algos?.length && <Hint>No robots yet. A robot watches the market for you and buys or sells by its own rules. <Link href="/simple/robots" className="text-acc">Set one up</Link>.</Hint>}
          {algos && algos.length > 0 && (
            <div className="space-y-3">
              <div className="text-[14px]">{running.length ? <><span className="text-up">●</span> {running.length} robot{running.length > 1 ? "s" : ""} working</> : <span className="text-dim">No robots running right now</span>}</div>
              {algos.filter((a) => a.status !== "STOPPED" || a.open_positions > 0).map((a) => (
                <div key={a.id} className="border border-line rounded-lg p-3">
                  <div className="flex justify-between gap-3"><span className="font-semibold truncate min-w-0" title={a.name}>{a.name}</span>
                    <span className={`shrink-0 text-[12px] ${a.status === "RUNNING" ? "text-up" : a.status === "PAUSED" ? "text-warn" : "text-dim"}`}>{a.status === "RUNNING" ? "Working" : a.status === "PAUSED" ? "Paused" : "Off · winding down"}</span></div>
                  <div className="text-dim text-[12.5px] mt-1">Watching {a.symbols.length} · holds {a.open_positions} · {a.closed_trades} finished trade{a.closed_trades === 1 ? "" : "s"}</div>
                  <div className={`text-[13px] mt-0.5 ${tone(a.realized_pnl + (a.unrealized_pnl || 0))}`}>Profit so far: {arrow(a.realized_pnl + (a.unrealized_pnl || 0))}{m(Math.abs(a.realized_pnl + (a.unrealized_pnl || 0)))}</div>
                </div>
              ))}
            </div>
          )}
        </SCard>
      </div>

      {(waiting.length > 0 || safety.length > 0) && (
        <FoldCard id="waiting" title="Waiting orders" count={waiting.length + safety.length}
          summary={[waiting.length ? `${waiting.length} placed by you` : "", safety.length ? `${safety.length} robot safety net${safety.length === 1 ? "" : "s"}` : ""].filter(Boolean).join(" · ")}>
          <Hint>These haven't happened yet. They go through automatically when the price is right and the market is open.</Hint>
          <div className="mt-3 space-y-2">
            {waiting.map((o) => (
              <div key={o.id} className="flex items-center gap-3 border border-line rounded-lg px-3 py-2">
                <Icon name="clock" size={16} className="text-warn" />
                <span className="flex-1">{describeWaiting(o, names)}</span>
                <span className="text-faint text-[12px]">by you</span>
                <button className="s-btn !py-1 !px-3 !text-[12.5px]" onClick={async () => { await api(`/api/orders/${o.id}`, { method: "DELETE" }).catch(() => {}); reloadOpen(); }}>Cancel</button>
              </div>
            ))}
            {safety.map((o) => (
              <div key={o.id} className="flex items-center gap-3 border border-line rounded-lg px-3 py-2">
                {o.order_type.startsWith("STOP") ? <Icon name="shieldCheck" size={16} className="text-acc" /> : <Icon name="target" size={16} className="text-up" />}
                <span className="flex-1">{describeWaiting(o, names)}</span>
                <span className="text-faint text-[12px]">{o.source === "ALGO" ? `robot${o.algo_name ? ": " + o.algo_name : ""}` : "by you"}</span>
              </div>
            ))}
          </div>
        </FoldCard>
      )}

      <FoldCard id="recent" title="What happened recently" count={recent?.length}
        summary={recent?.[0] ? <>Latest: {describeDone(recent[0], names)} · {ago(recent[0].created_at)}</> : undefined}>
        {!recent?.length && <Hint>Nothing yet. Your buys and sells will show up here.</Hint>}
        <div className="divide-y divide-line">
          {recent?.map((o) => (
            <div key={o.id} className="flex items-center gap-3 py-2.5">
              <StatusIcon o={o} />
              <span className="flex-1">{describeDone(o, names)}</span>
              <span className="text-faint text-[12px]">{o.source === "ALGO" ? `robot${o.algo_name ? ": " + o.algo_name : ""}` : "you"} · {ago(o.created_at)}</span>
            </div>
          ))}
        </div>
      </FoldCard>
    </div>
  );
}

function Tile({ label, value, cls = "" }: { label: string; value: string; cls?: string }) {
  return <div><div className="text-dim text-[12.5px]">{label}</div><div className={`num text-[20px] mt-0.5 ${cls}`}>{value}</div></div>;
}

function units(symbol: string, n: number, crypto: boolean) {
  return crypto ? `${qty(n)} ${symbol.split("-")[0]}` : `${qty(n)} share${n === 1 ? "" : "s"}`;
}

function Holding({ p, name, m }: { p: PositionRow; name: string; m: (v: number | null | undefined, sign?: boolean) => string }) {
  const crypto = p.asset_class === "crypto";
  const up = (p.unrealized_pnl || 0) >= 0;
  return (
    <div className={`flex items-center gap-4 border border-line rounded-lg px-4 py-3 ${rowTone(p.unrealized_pnl)}`}>
      <div className="flex-1 min-w-0">
        <div className="font-semibold text-[15px] truncate">{name} <span className="text-faint font-normal text-[12px] num">{p.symbol}</span></div>
        <div className="text-dim text-[13px]">
          {p.direction === "SHORT" ? "Bet against: " : ""}{units(p.symbol, Math.abs(p.quantity), crypto)} · bought at {localMoney(p.avg_price, p.currency)}{crypto ? "" : " each"}, now {localMoney(p.mark, p.currency)}
          {(p.algo_quantity || 0) > 0 && <span className="text-faint"> · {p.manual_quantity ? "partly " : ""}bought by a robot</span>}
        </div>
      </div>
      <div className="hidden md:block" title="Last 30 days"><Sparkline symbol={p.symbol} /></div>
      <div className="text-right">
        <div className="num text-[16px]">{m(p.market_value)}</div>
        <div className={`text-[13px] ${p.unrealized_pnl === null ? "text-dim" : up ? "text-up" : "text-down"}`}>
          {p.unrealized_pnl === null ? "price unavailable" : `${up ? "▲ up" : "▼ down"} ${m(Math.abs(p.unrealized_pnl))} (${pct(p.unrealized_pct)})`}
        </div>
      </div>
      <Link href={`/simple/trade?symbol=${encodeURIComponent(p.symbol)}`} className="s-btn !py-1.5 !text-[13px]">Buy / Sell</Link>
    </div>
  );
}

const nm = (o: Order, names: Record<string, string>) => names[o.symbol] || o.symbol;
const howMany = (o: Order, names: Record<string, string>) =>
  o.symbol.includes("-") ? `${qty(o.quantity)} ${nm(o, names)}` : `${qty(o.quantity)} ${nm(o, names)} share${o.quantity === 1 ? "" : "s"}`;

function describeWaiting(o: Order, names: Record<string, string>) {
  const what = howMany(o, names);
  if (o.order_type === "STOP" || o.order_type === "TRAILING_STOP")
    return o.side === "SELL" ? `Safety net: sell ${what} automatically if the price falls to ${localMoney(o.stop_price, o.currency)}`
      : `Buy ${what} if the price rises to ${localMoney(o.stop_price, o.currency)}`;
  if (o.parent_id && o.side === "SELL") return `Target: sell ${what} automatically if the price reaches ${localMoney(o.limit_price, o.currency)}`;
  return o.side === "BUY" ? `Buy ${what} when the market opens, paying no more than ${localMoney(o.limit_price, o.currency)} each`
    : `Sell ${what} when the market opens, for no less than ${localMoney(o.limit_price, o.currency)} each`;
}

function describeDone(o: Order, names: Record<string, string>) {
  const what = howMany(o, names);
  const verb = o.side === "BUY" ? "buy" : "sell";
  if (o.status === "FILLED") return <>{o.side === "BUY" ? "Bought" : "Sold"} {what} at <span className="num">{localMoney(o.avg_fill_price, o.currency)}</span>{o.symbol.includes("-") ? "" : " each"}</>;
  if (o.status === "REJECTED") return <>Couldn't {verb} {what}: <span className="text-dim">{plainReason(o.reject_reason)}</span></>;
  if (o.status === "EXPIRED") return <>Order to {verb} {what} ran out of time and was dropped</>;
  return <>Cancelled the order to {verb} {what}{o.reject_reason ? <span className="text-dim"> ({o.reject_reason})</span> : ""}</>;
}

function StatusIcon({ o }: { o: Order }) {
  if (o.status === "FILLED") return o.side === "BUY" ? <IconTile name="arrowUp" size={14} tone="up" /> : <IconTile name="arrowDown" size={14} tone="down" />;
  if (o.status === "REJECTED") return <IconTile name="alert" size={14} tone="dim" />;
  return <IconTile name="x" size={14} tone="dim" />;
}
