"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import { arrow, dt, money, pct, px, qty, rowTone, tone } from "@/lib/format";
import type { Instrument, Order, Quote, Summary } from "@/lib/types";
import { localPx } from "@/lib/ccy";
import { Empty, StatusBadge } from "./ui";

const TYPES = [["MARKET", "Market"], ["LIMIT", "Limit"], ["STOP", "Stop"], ["STOP_LIMIT", "Stop-Limit"], ["TRAILING_STOP", "Trailing Stop"]] as const;

export function OrderTicket({ symbol, quote, inst, summary, onPlaced }:
  { symbol: string; quote?: Quote; inst?: Instrument | null; summary?: Summary | null; onPlaced: () => void }) {
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [type, setType] = useState<string>("MARKET");
  const [q, setQ] = useState("1");
  const [limit, setLimit] = useState("");
  const [stop, setStop] = useState("");
  const [trailMode, setTrailMode] = useState<"pct" | "amt">("pct");
  const [trail, setTrail] = useState("2");
  const [tif, setTif] = useState("GTC");
  const [sl, setSl] = useState("");
  const [tp, setTp] = useState("");
  const [tag, setTag] = useState("");
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => { setLimit(""); setStop(""); setSl(""); setTp(""); setResult(null); setQ(inst?.asset_class === "crypto" ? "0.01" : "1"); }, [symbol, inst?.asset_class]);

  const pos = summary?.positions.find((p) => p.symbol === symbol);
  const needLimit = type === "LIMIT" || type === "STOP_LIMIT";
  const needStop = type === "STOP" || type === "STOP_LIMIT";
  const ref = needLimit ? Number(limit) : needStop ? Number(stop) : quote?.last ?? 0;
  const ccy = inst?.currency || "USD";
  const usdPerUnit = ccy === "USD" ? 1 : ccy === "GBp" ? (summary?.fx?.GBP?.usd_per_unit ?? NaN) / 100 : (summary?.fx?.[ccy]?.usd_per_unit ?? NaN);
  const notionalLocal = Number(q) * (ref || 0);
  const notional = notionalLocal * usdPerUnit; // USD
  const estComm = useMemo(() => {
    if (!summary || !notional || !isFinite(notional)) return 0;
    const s = summary.settings;
    const fee = ccy !== "USD" ? notional * (summary.fx_fee_bps ?? 25) / 10000 : 0;
    if (inst?.market_hours === "LSE") return 3 * (ccy === "GBp" ? 100 : 1) * usdPerUnit + (side === "BUY" && inst.asset_class === "equity" ? notional * 0.005 : 0) + fee;
    if (inst?.market_hours === "NSE") return notional * (side === "BUY" ? 0.00122 : 0.00107) + Math.min(20, notionalLocal * 0.0003) * 1.18 * usdPerUnit + fee;
    if (inst?.asset_class === "crypto") return notional * s.crypto_commission_pct;
    return Math.min(Math.max(Number(q) * s.commission_per_share, s.commission_min), notional * s.commission_max_pct);
  }, [summary, notional, notionalLocal, q, inst, ccy, usdPerUnit, side]);

  const submit = async () => {
    setBusy(true); setResult(null);
    try {
      const body: any = { symbol, side, order_type: type, quantity: q, time_in_force: tif };
      if (needLimit) body.limit_price = limit;
      if (needStop) body.stop_price = stop;
      if (type === "TRAILING_STOP") trailMode === "pct" ? (body.trail_percent = trail) : (body.trail_amount = trail);
      if (sl) body.stop_loss = sl;
      if (tp) body.take_profit = tp;
      if (tag) body.strategy_tag = tag;
      const o = await api<Order & { risk_warnings?: { message: string }[] }>("/api/orders", { method: "POST", body });
      const warn = o.risk_warnings?.length ? ` · ⚠ ${o.risk_warnings.map((w) => w.message).join("; ")}` : "";
      if (o.status === "REJECTED") setResult({ ok: false, text: `Rejected: ${o.reject_reason}` });
      else if (o.status === "FILLED") setResult({ ok: true, text: `Filled ${qty(o.filled_quantity)} @ ${px(o.avg_fill_price)}${warn}` });
      else setResult({ ok: true, text: `${o.status.replace("_", " ")} · order #${o.id}${warn}` });
      onPlaced();
    } catch (e: any) {
      setResult({ ok: false, text: e.message });
    } finally { setBusy(false); }
  };

  const viewOnly = inst && !inst.tradable;
  return (
    <div className="p-3 space-y-2.5">
      <div className="grid grid-cols-2 gap-1">
        {(["BUY", "SELL"] as const).map((s) => (
          <button key={s} onClick={() => setSide(s)} className={`py-1.5 font-semibold tracking-wider border ${side === s
            ? s === "BUY" ? "bg-up/20 border-up text-up" : "bg-down/20 border-down text-down" : "border-line2 text-dim"}`}>
            {s === "BUY" ? "BUY" : "SELL / SHORT"}</button>
        ))}
      </div>
      <div className="flex items-center justify-between num text-[12px]">
        <span className="text-dim">Last</span>
        <span>{px(quote?.last)} <StatusBadge status={quote?.status} source={quote?.source} asOf={quote?.as_of} /></span>
      </div>
      <label className="block"><div className="lbl mb-1">Order type</div>
        <select className="inp w-full" value={type} onChange={(e) => setType(e.target.value)}>
          {TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select></label>
      <div className="grid grid-cols-2 gap-2">
        <label><div className="lbl mb-1">Quantity</div><input className="inp w-full num" value={q} onChange={(e) => setQ(e.target.value)} /></label>
        <label><div className="lbl mb-1">Time in force</div>
          <select className="inp w-full" value={tif} onChange={(e) => setTif(e.target.value)}><option>GTC</option><option>DAY</option></select></label>
        {needStop && <label><div className="lbl mb-1">Stop price</div><input className="inp w-full num" value={stop} onChange={(e) => setStop(e.target.value)} placeholder={px(quote?.last)} /></label>}
        {needLimit && <label><div className="lbl mb-1">Limit price</div><input className="inp w-full num" value={limit} onChange={(e) => setLimit(e.target.value)} placeholder={px(quote?.last)} /></label>}
        {type === "TRAILING_STOP" && <>
          <label><div className="lbl mb-1">Trail by</div>
            <select className="inp w-full" value={trailMode} onChange={(e) => setTrailMode(e.target.value as any)}><option value="pct">Percent</option><option value="amt">Amount ($)</option></select></label>
          <label><div className="lbl mb-1">Trail {trailMode === "pct" ? "%" : "$"}</div><input className="inp w-full num" value={trail} onChange={(e) => setTrail(e.target.value)} /></label>
        </>}
      </div>
      <details className="border border-line">
        <summary className="px-2 py-1 cursor-pointer text-dim">Bracket: stop-loss / take-profit</summary>
        <div className="grid grid-cols-2 gap-2 p-2">
          <label><div className="lbl mb-1">Stop-loss</div><input className="inp w-full num" value={sl} onChange={(e) => setSl(e.target.value)} /></label>
          <label><div className="lbl mb-1">Take-profit</div><input className="inp w-full num" value={tp} onChange={(e) => setTp(e.target.value)} /></label>
          <label className="col-span-2"><div className="lbl mb-1">Strategy tag (optional)</div><input className="inp w-full" value={tag} onChange={(e) => setTag(e.target.value)} placeholder="e.g. breakout" /></label>
        </div>
      </details>
      <div className="border border-line p-2 space-y-1 num text-[12px]">
        {ccy !== "USD" && <Row k={`Notional (${ccy})`} v={localPx(notionalLocal || null, ccy)} />}
        <Row k="Est. notional (USD)" v={isFinite(notional) ? money(notional || null) : "FX rate unavailable"} />
        <Row k={ccy === "USD" ? "Est. commission" : "Est. costs incl. tax + FX fee"} v={money(estComm || null)} />
        <Row k="Buying power" v={money(summary?.buying_power)} />
        <Row k="Position" v={pos ? `${qty(pos.quantity)} @ ${px(pos.avg_price)}` : "flat"} />
        <Row k="Account" v={summary?.margin_enabled ? "Margin (Reg T)" : "Cash (no shorting)"} />
      </div>
      {viewOnly ? (
        <div className="text-warn text-[12px]">{symbol} is view-only ({inst?.asset_class}, {inst?.currency}). Indices and FX pairs can't be traded: use an ETF such as SPY, ISF.L or NIFTYBEES.NS.</div>
      ) : (
        <button disabled={busy || !q} onClick={submit}
          className={`w-full py-2 font-semibold tracking-wider ${side === "BUY" ? "bg-up/80 hover:bg-up text-black" : "bg-down/80 hover:bg-down text-white"} disabled:opacity-50`}>
          {busy ? "Sending…" : `${side} ${q} ${symbol} · ${TYPES.find((t) => t[0] === type)?.[1]}`}
        </button>
      )}
      {result && <div className={result.ok ? "text-up" : "text-down"}>{result.text}</div>}
      <p className="text-faint text-[11.5px] leading-snug">Simulated execution: buys pay the ask, sells hit the bid, plus slippage and commission. Fills need a fresh quote and an open market.
        {ccy !== "USD" && " Your USD cash is converted at the live rate (plus FX fee); UK buys include 0.5% stamp duty, Indian trades include STT and exchange charges."}</p>
    </div>
  );
}

function Row({ k, v }: { k: string; v: string }) {
  return <div className="flex justify-between"><span className="text-dim">{k}</span><span>{v}</span></div>;
}

export function PositionsTable({ summary, onAction }: { summary?: Summary | null; onAction?: () => void }) {
  const close = async (symbol: string, quantity: number) => {
    const side = quantity > 0 ? "SELL" : "BUY";
    const r = await api<Order>("/api/orders", { method: "POST", body: { symbol, side, order_type: "MARKET", quantity: String(Math.abs(quantity)) } }).catch((e) => ({ status: "ERR", reject_reason: e.message } as any));
    if (r.status === "REJECTED" || r.status === "ERR") alert(r.reject_reason);
    onAction?.();
  };
  if (!summary) return <Empty>Loading…</Empty>;
  if (!summary.positions.length) return <Empty>No open positions.</Empty>;
  return (
    <table className="tbl">
      <thead><tr><th>Symbol</th><th>Side</th><th>Qty</th><th>Source</th><th>Avg</th><th>Mark</th><th>Value (USD)</th><th>Unrl P&L (USD)</th><th>%</th><th>Day (USD)</th><th>Weight</th><th>Data</th><th /></tr></thead>
      <tbody>{summary.positions.map((p) => (
        <tr key={p.symbol} className={rowTone(p.unrealized_pnl)}>
          <td><Link href={`/terminal?symbol=${encodeURIComponent(p.symbol)}`} className="num font-semibold hover:text-acc">{p.symbol}</Link></td>
          <td className={p.direction === "LONG" ? "text-up" : "text-down"}>{p.direction}</td>
          <td className="num">{qty(p.quantity)}</td>
          <td className="text-[11.5px]">{!p.algo_quantity ? <span className="text-dim">manual</span>
            : !p.manual_quantity ? <span className="text-acc">algo</span>
            : <span title={`algo ${p.algo_quantity} / manual ${p.manual_quantity}`} className="text-warn">mixed</span>}</td>
          <td className="num">{localPx(p.avg_price, p.currency, p.avg_price < 1 ? 6 : 2)}</td>
          <td className="num">{localPx(p.mark, p.currency, (p.mark ?? 2) < 1 ? 6 : 2)}</td>
          <td className="num">{money(p.market_value)}</td>
          <td className={`num ${tone(p.unrealized_pnl)}`}>{arrow(p.unrealized_pnl)}{money(p.unrealized_pnl == null ? p.unrealized_pnl : Math.abs(p.unrealized_pnl))}</td>
          <td className={`num ${tone(p.unrealized_pct)}`}>{pct(p.unrealized_pct)}</td>
          <td className={`num ${tone(p.day_change_value)}`}>{arrow(p.day_change_value)}{money(p.day_change_value == null ? p.day_change_value : Math.abs(p.day_change_value))}</td>
          <td className="num text-dim">{p.weight_pct != null ? p.weight_pct.toFixed(1) + "%" : "—"}</td>
          <td><StatusBadge status={p.quote_status} asOf={p.quote_as_of} /></td>
          <td><button className="text-dim hover:text-warn" onClick={() => close(p.symbol, p.quantity)}>Close</button></td>
        </tr>))}
      </tbody>
    </table>
  );
}

export function OrdersTable({ orders, onAction, showAll = false }: { orders?: Order[] | null; onAction?: () => void; showAll?: boolean }) {
  const cancel = async (id: number) => { await api(`/api/orders/${id}`, { method: "DELETE" }).catch((e) => alert(e.message)); onAction?.(); };
  const modify = async (o: Order) => {
    const field = o.order_type === "LIMIT" || o.order_type === "STOP_LIMIT" ? "limit_price" : o.order_type === "STOP" ? "stop_price" : null;
    const v = prompt(field ? `New ${field.replace("_", " ")} for #${o.id}` : `New quantity for #${o.id}`, String(field ? (o as any)[field] : o.quantity));
    if (!v) return;
    await api(`/api/orders/${o.id}`, { method: "PATCH", body: field ? { [field]: v } : { quantity: v } }).catch((e) => alert(e.message));
    onAction?.();
  };
  if (!orders) return <Empty>Loading…</Empty>;
  if (!orders.length) return <Empty>No orders.</Empty>;
  return (
    <table className="tbl">
      <thead><tr><th>#</th><th>Time</th><th>Source</th><th>Symbol</th><th>Side</th><th>Type</th><th>Qty</th><th>Filled</th><th>Limit</th><th>Stop</th><th>Avg Fill</th><th>TIF</th><th>Status</th><th /></tr></thead>
      <tbody>{orders.map((o) => {
        const working = o.status === "WORKING" || o.status === "PARTIALLY_FILLED";
        return (
          <tr key={o.id}>
            <td className="num text-dim">{o.id}{o.parent_id ? <span className="text-faint"> ↳{o.parent_id}</span> : null}</td>
            <td className="num text-dim">{dt(o.created_at)}</td>
            <td className="text-[11.5px]">{o.source === "ALGO" ? <span className="text-acc" title="placed by an algorithm">⚙ {o.algo_name || `algo #${o.algo_id}`}</span> : <span className="text-dim">manual</span>}</td>
            <td className="num font-semibold">{o.symbol}{o.currency && o.currency !== "USD" ? <span className="text-faint text-[10.5px] ml-1">{o.currency}</span> : null}</td>
            <td className={o.side === "BUY" ? "text-up" : "text-down"}>{o.side}</td>
            <td>{o.order_type.replace("_", " ")}{o.triggered ? " ✓" : ""}{o.trail_percent ? ` ${o.trail_percent}%` : o.trail_amount ? ` $${o.trail_amount}` : ""}</td>
            <td className="num">{qty(o.quantity)}</td>
            <td className="num">{qty(o.filled_quantity)}</td>
            <td className="num">{px(o.limit_price)}</td>
            <td className="num">{px(o.stop_price)}</td>
            <td className="num">{px(o.avg_fill_price)}</td>
            <td>{o.time_in_force}</td>
            <td title={o.reject_reason || ""} className={o.status === "FILLED" ? "text-up" : o.status === "REJECTED" ? "text-down" : working ? "text-warn" : "text-dim"}>
              {o.status.replace("_", " ")}{o.reject_reason && !working ? <span className="text-faint ml-1 inline-block max-w-[220px] truncate align-bottom">· {o.reject_reason}</span> : null}
            </td>
            <td>{working && <span className="flex gap-2 justify-end">
              {o.order_type !== "MARKET" && <button className="text-dim hover:text-acc" onClick={() => modify(o)}>Modify</button>}
              <button className="text-dim hover:text-down" onClick={() => cancel(o.id)}>Cancel</button></span>}</td>
          </tr>);
      })}</tbody>
    </table>
  );
}
