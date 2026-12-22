"use client";

import { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { usePoll, useQuotes } from "@/lib/hooks";
import { cmoney, useDisplayCcy } from "@/lib/ccy";
import { pct, qty as fmtQty } from "@/lib/format";
import type { Bar, Instrument, Order, Summary } from "@/lib/types";
import MiniChart from "@/components/MiniChart";
import Icon from "@/components/Icon";
import Sparkline from "@/components/Sparkline";
import { CCY_SIGN, GROUPS, Hint, SCard, localMoney, majorCcy, marketWord, opensText, plainReason, shortName, useNames } from "@/components/Simple";

function Trade() {
  const sp = useSearchParams();
  const router = useRouter();
  const symbol = (sp.get("symbol") || "").toUpperCase();
  const pick = (s: string) => router.push(`/simple/trade?symbol=${encodeURIComponent(s)}`);
  return (
    <div className="space-y-5">
      <Finder onPick={pick} compact={!!symbol} />
      {symbol ? <Stock key={symbol} symbol={symbol} /> : <Popular onPick={pick} />}
    </div>
  );
}

export default function Page() { return <Suspense><Trade /></Suspense>; }

function Finder({ onPick, compact }: { onPick: (s: string) => void; compact: boolean }) {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Instrument[]>([]);
  const [msg, setMsg] = useState<string | null>(null);
  useEffect(() => {
    if (!q) { setRes([]); return; }
    const t = setTimeout(() => api<Instrument[]>(`/api/market/instruments?q=${encodeURIComponent(q)}&limit=8`)
      .then((r) => setRes(r.filter((i) => i.tradable))).catch(() => {}), 150);
    return () => clearTimeout(t);
  }, [q]);
  const lookup = async () => {
    setMsg(null);
    try { const i = await api<Instrument>("/api/market/instruments/resolve", { method: "POST", body: { symbol: q } }); setQ(""); onPick(i.symbol); }
    catch { setMsg(`Couldn't find "${q}". Try the company's ticker, like AAPL for Apple, BP.L for BP or TCS.NS for TCS.`); }
  };
  return (
    <SCard title={compact ? undefined : "What do you want to buy or sell?"}>
      <div className="relative">
        <Icon name="search" size={17} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-faint pointer-events-none" />
        <input className="s-inp w-full !pl-10" placeholder="Search a company, e.g. Apple, Tesla, Shell, Reliance, Bitcoin" value={q}
          onChange={(e) => { setQ(e.target.value); setMsg(null); }}
          onKeyDown={(e) => { if (e.key === "Enter" && q) { if (res[0]) { setQ(""); onPick(res[0].symbol); } else lookup(); } }} />
        {q && (
          <div className="absolute z-40 top-full mt-1 w-full s-card !p-1 shadow-xl">
            {res.map((i) => (
              <button key={i.symbol} onClick={() => { setQ(""); onPick(i.symbol); }} className="w-full flex items-center gap-3 px-3 py-2 rounded-md hover:bg-panel2 text-left">
                <span className="font-semibold">{shortName(i.name)}</span>
                <span className="num text-faint text-[12px]">{i.symbol}</span>
                <span className="ml-auto text-faint text-[12px]">{marketWord(i.market_hours)}</span>
              </button>
            ))}
            <button onClick={lookup} className="w-full text-left px-3 py-2 rounded-md hover:bg-panel2 text-acc">Look up “{q}”…</button>
          </div>
        )}
      </div>
      {msg && <div className="text-warn mt-2">{msg}</div>}
    </SCard>
  );
}

function Popular({ onPick }: { onPick: (s: string) => void }) {
  const all = GROUPS.flatMap((g) => g.symbols);
  const quotes = useQuotes(all);
  const names = useNames();
  return (
    <div className="grid grid-cols-2 gap-5">
      {GROUPS.map((g) => (
        <SCard key={g.label} title={g.label}>
          <div className="divide-y divide-line">
            {g.symbols.map((s) => {
              const q = quotes[s];
              const c = q?.change_pct;
              return (
                <button key={s} onClick={() => onPick(s)} className="w-full flex items-center gap-3 py-2 hover:bg-panel2 px-1 rounded text-left">
                  <span className="flex-1 font-medium">{names[s] || s}</span>
                  <Sparkline symbol={s} width={64} height={22} />
                  <span className="num">{localMoney(q?.last, q?.currency)}</span>
                  <span className={`num w-[78px] text-right text-[13px] ${c == null ? "text-dim" : c >= 0 ? "text-up" : "text-down"}`}>{c == null ? "—" : `${c >= 0 ? "▲" : "▼"} ${Math.abs(c).toFixed(2)}%`}</span>
                </button>
              );
            })}
          </div>
        </SCard>
      ))}
      <p className="col-span-2 text-faint text-[12px]">Prices come from Yahoo Finance and can be up to 15 to 20 minutes behind. ▲/▼ is today's change.</p>
    </div>
  );
}

const RANGES = [{ k: "1M", n: 22 }, { k: "6M", n: 126 }, { k: "1Y", n: 252 }, { k: "5Y", n: 99999 }];

function Stock({ symbol }: { symbol: string }) {
  const quotes = useQuotes([symbol]);
  const q = quotes[symbol];
  const [inst, setInst] = useState<Instrument | null>(null);
  const [bars, setBars] = useState<Bar[]>([]);
  const [range, setRange] = useState("6M");
  const { data: status } = usePoll<{ sessions: { market: string; open: boolean }[] }>("/api/market/status", 60000);
  const { data: s, reload } = usePoll<Summary>("/api/account/summary", 10000);
  const { data: open, reload: reloadOpen } = usePoll<Order[]>("/api/orders?status=open&limit=100", 10000);

  useEffect(() => {
    api<Instrument>("/api/market/instruments/resolve", { method: "POST", body: { symbol } }).then(setInst).catch(() => setInst(null));
    api<{ bars: Bar[] }>(`/api/market/history?symbol=${encodeURIComponent(symbol)}&interval=1d`).then((h) => setBars(h.bars || [])).catch(() => {});
  }, [symbol]);

  const shown = useMemo(() => bars.slice(-(RANGES.find((r) => r.k === range)?.n || 126)), [bars, range]);
  const change = shown.length > 1 ? (shown[shown.length - 1].close / shown[0].close - 1) * 100 : null;
  const series = useMemo(() => [{ name: "", color: (change ?? 0) >= 0 ? "#16c784" : "#ea3943", data: shown.map((b) => ({ time: b.time, value: b.close })) }], [shown, change]);

  const hours = inst?.market_hours;
  const isOpen = hours === "24x7" ? true : status?.sessions.find((x) => x.market === hours)?.open ?? false;
  const pos = s?.positions.find((p) => p.symbol === symbol);
  const mine = open?.filter((o) => o.symbol === symbol && !o.parent_id && o.source !== "ALGO") || [];
  const name = inst ? shortName(inst.name) : symbol;
  const day = q?.change_pct;
  const refresh = () => { reload(); reloadOpen(); };

  return (
    <div className="grid grid-cols-5 gap-5">
      <SCard className="col-span-3">
        <div className="flex items-start gap-3">
          <div className="flex-1">
            <div className="text-[22px] font-semibold">{name}</div>
            <div className="text-faint text-[12.5px] num">{symbol} · {marketWord(hours)}</div>
          </div>
          <div className="text-right">
            <div className="num text-[26px] font-semibold">{localMoney(q?.last, q?.currency)}</div>
            <div className={`text-[14px] ${day == null ? "text-dim" : day >= 0 ? "text-up" : "text-down"}`}>
              {day == null ? "—" : `${day >= 0 ? "▲ up" : "▼ down"} ${Math.abs(day).toFixed(2)}% today`}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2 mt-4 mb-2">
          {RANGES.map((r) => <button key={r.k} className="s-chip" data-on={range === r.k} onClick={() => setRange(r.k)}>{r.k}</button>)}
          {change !== null && <span className={`ml-auto text-[13px] ${change >= 0 ? "text-up" : "text-down"}`}>{change >= 0 ? "Up" : "Down"} {Math.abs(change).toFixed(1)}% over {range === "5Y" ? "the whole chart" : range === "1Y" ? "1 year" : range === "6M" ? "6 months" : "1 month"}</span>}
        </div>
        {shown.length ? <MiniChart series={series} height={260} area /> : <div className="h-[260px] skel" />}
        <div className={`mt-3 rounded-lg px-3 py-2 text-[13px] ${isOpen ? "bg-up/10 text-up" : "bg-warn/10 text-warn"}`}>
          {isOpen ? `● The ${marketWord(hours)} is open now, so orders go through straight away.` : `● The ${marketWord(hours)} is closed right now. ${opensText(hours)}.`}
        </div>
        <p className="text-faint text-[11.5px] mt-2">Price from Yahoo Finance, may be delayed by up to 20 minutes. <Link className="text-acc" href={`/terminal?symbol=${encodeURIComponent(symbol)}`}>See it in the Pro terminal →</Link></p>
      </SCard>

      <div className="col-span-2 space-y-5">
        {inst && !inst.tradable ? <SCard><Hint>{name} can be looked at but not traded here.</Hint></SCard> :
          <Ticket symbol={symbol} name={name} inst={inst} last={q?.last ?? null} ccy={q?.currency || inst?.currency} isOpen={isOpen}
            pos={pos} fx={s?.fx} cash={s?.buying_power} onDone={refresh} />}
        {mine.length > 0 && (
          <SCard title="Waiting to go through">
            {mine.map((o) => (
              <div key={o.id} className="flex items-center gap-2 py-1.5">
                <span className="flex-1 text-[13px] flex items-center gap-2"><Icon name="clock" size={15} className="text-warn" /> {o.side === "BUY" ? "Buy" : "Sell"} {fmtQty(o.quantity)} at up to {localMoney(o.limit_price, o.currency)}</span>
                <button className="s-btn !py-1 !px-3 !text-[12.5px]" onClick={async () => { await api(`/api/orders/${o.id}`, { method: "DELETE" }).catch(() => {}); refresh(); }}>Cancel</button>
              </div>
            ))}
          </SCard>
        )}
      </div>
    </div>
  );
}

type Fx = Summary["fx"];

function Ticket({ symbol, name, inst, last, ccy, isOpen, pos, fx, cash, onDone }:
  { symbol: string; name: string; inst: Instrument | null; last: number | null; ccy?: string; isOpen: boolean;
    pos?: Summary["positions"][number]; fx: Fx; cash?: number; onDone: () => void }) {
  const [side, setSide] = useState<"BUY" | "SELL">("BUY");
  const [amount, setAmount] = useState("500");
  const [sellQty, setSellQty] = useState<string>("");
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);
  const [dccy] = useDisplayCcy();
  const crypto = inst?.asset_class === "crypto";
  const major = majorCcy(ccy);
  const sign = CCY_SIGN[major];
  const unitPx = last == null ? null : ccy === "GBp" ? last / 100 : last; // price per share in pounds/rupees/dollars
  const usdPer = major === "USD" ? 1 : fx?.[major]?.usd_per_unit ?? null;
  const owned = pos && pos.quantity > 0 ? pos.quantity : 0;

  const buyQty = (() => {
    const a = parseFloat(amount);
    if (!unitPx || !isFinite(a) || a <= 0) return 0;
    return crypto ? Math.floor((a / unitPx) * 1e6) / 1e6 : Math.floor(a / unitPx);
  })();
  const sq = (() => { const v = parseFloat(sellQty || String(owned)); return isFinite(v) && v > 0 ? Math.min(v, owned) : 0; })();
  const n = side === "BUY" ? buyQty : sq;
  const cost = unitPx ? n * unitPx : 0;
  const thing = crypto ? `${fmtQty(n)} ${symbol.split("-")[0]}` : `${fmtQty(n)} ${name} share${n === 1 ? "" : "s"}`;
  const usdTxt = usdPer && major !== "USD" ? ` (about ${cmoney(cost * usdPer, dccy, fx)})` : "";

  const place = async () => {
    if (!last || !n) return;
    setBusy(true); setResult(null);
    const body: Record<string, unknown> = { symbol, side, quantity: String(n), time_in_force: "GTC" };
    if (isOpen) body.order_type = "MARKET";
    else { body.order_type = "LIMIT"; body.limit_price = (side === "BUY" ? last * 1.02 : last * 0.98).toFixed(2); }
    try {
      const o = await api<Order>("/api/orders", { method: "POST", body });
      if (o.status === "REJECTED") setResult({ ok: false, text: plainReason(o.reject_reason) });
      else if (o.status === "FILLED") setResult({ ok: true, text: `Done! You ${side === "BUY" ? "bought" : "sold"} ${thing} at ${localMoney(o.avg_fill_price, o.currency)}${crypto ? "" : " each"}.` });
      else setResult({ ok: true, text: `Order placed. It will go through when the ${marketWord(inst?.market_hours)} opens, as long as the price is ${side === "BUY" ? "no more than" : "no less than"} ${localMoney(Number(body.limit_price), ccy)}. You can cancel it any time before then.` });
    } catch (e: any) { setResult({ ok: false, text: plainReason(e.message) }); }
    setBusy(false); setConfirm(false); onDone();
  };

  return (
    <SCard>
      <div className="grid grid-cols-2 gap-2 mb-4">
        <button className={`s-btn ${side === "BUY" ? "s-buy" : ""}`} onClick={() => { setSide("BUY"); setConfirm(false); setResult(null); }}>Buy</button>
        <button className={`s-btn ${side === "SELL" ? "s-sell" : ""}`} onClick={() => { setSide("SELL"); setConfirm(false); setResult(null); }}>Sell</button>
      </div>

      {owned > 0 && <div className="text-[13px] text-dim mb-3">You own {crypto ? `${fmtQty(owned)} ${symbol.split("-")[0]}` : `${fmtQty(owned)} share${owned === 1 ? "" : "s"}`} of {name}.</div>}

      {side === "BUY" ? (
        <>
          <label className="block text-[13px] text-dim mb-1">How much do you want to spend? ({sign})</label>
          <div className="flex gap-2">
            <input className="s-inp flex-1 num" inputMode="decimal" value={amount} onChange={(e) => { setAmount(e.target.value.replace(/[^0-9.]/g, "")); setConfirm(false); }} />
          </div>
          <div className="flex gap-1.5 mt-2">
            {(major === "INR" ? [5000, 25000, 100000] : [100, 500, 2000]).map((v) => <button key={v} className="s-chip" onClick={() => { setAmount(String(v)); setConfirm(false); }}>{sign}{v.toLocaleString("en-GB")}</button>)}
          </div>
          <div className="mt-3 text-[13.5px] min-h-[40px]">
            {!unitPx ? <span className="text-dim">Waiting for a price…</span>
              : n === 0 ? <span className="text-warn">That's not enough for one share. One share costs {localMoney(last, ccy)}.</span>
              : <>That buys <b>{thing}</b> at about {localMoney(last, ccy)}{crypto ? "" : " each"}, so about <b>{sign}{cost.toLocaleString("en-GB", { maximumFractionDigits: 2 })}</b>{usdTxt}.</>}
          </div>
          {cash !== undefined && <div className="text-faint text-[12px] mt-1">Cash available: {cmoney(cash, dccy, fx)}</div>}
        </>
      ) : owned <= 0 ? (
        <Hint>You don't own any {name} yet, so there's nothing to sell.</Hint>
      ) : (
        <>
          <label className="block text-[13px] text-dim mb-1">How many do you want to sell?</label>
          <div className="flex gap-2">
            <input className="s-inp flex-1 num" inputMode="decimal" placeholder={fmtQty(owned)} value={sellQty} onChange={(e) => { setSellQty(e.target.value.replace(/[^0-9.]/g, "")); setConfirm(false); }} />
            <button className="s-btn" onClick={() => { setSellQty(String(owned)); setConfirm(false); }}>All</button>
          </div>
          <div className="mt-3 text-[13.5px]">That's <b>{thing}</b> for about <b>{sign}{cost.toLocaleString("en-GB", { maximumFractionDigits: 2 })}</b>{usdTxt}.</div>
        </>
      )}

      {!(side === "SELL" && owned <= 0) && (
        <div className="mt-4">
          {!confirm ? (
            <button disabled={!n || !last || busy} className={`s-btn w-full ${side === "BUY" ? "s-buy" : "s-sell"}`} onClick={() => setConfirm(true)}>
              {side === "BUY" ? "Buy" : "Sell"} {n ? thing : ""}{isOpen ? "" : " when the market opens"}
            </button>
          ) : (
            <div className="reveal rounded-lg border border-line2 p-3 space-y-3">
              <div className="text-[13.5px]">
                {isOpen ? <>You're about to <b>{side === "BUY" ? "buy" : "sell"} {thing}</b> right now at the market price (about {localMoney(last, ccy)}{crypto ? "" : " each"}).</>
                  : <>The market is closed, so this will wait and {side === "BUY" ? "buy" : "sell"} <b>{thing}</b> when it opens, but only if the price is {side === "BUY" ? "below" : "above"} {localMoney(last ? (side === "BUY" ? last * 1.02 : last * 0.98) : null, ccy)} (2% {side === "BUY" ? "above" : "below"} the last price), so you're protected from a big jump.</>}
                {" "}A small fee{major === "GBP" && side === "BUY" ? " and UK stamp duty (0.5%)" : major === "INR" ? " and Indian taxes" : ""} is added.
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button className="s-btn" onClick={() => setConfirm(false)}>Go back</button>
                <button disabled={busy} className={`s-btn ${side === "BUY" ? "s-buy" : "s-sell"}`} onClick={place}>{busy ? "Sending…" : "Yes, do it"}</button>
              </div>
            </div>
          )}
        </div>
      )}

      {result && <div className={`reveal mt-3 rounded-lg px-3 py-2 text-[13.5px] ${result.ok ? "bg-up/10 text-up" : "bg-down/10 text-down"}`}>{result.text}</div>}
      <p className="text-faint text-[11.5px] mt-3">This is practice money. Nothing here is real or sent to a broker.</p>
    </SCard>
  );
}
