"use client";

import { useEffect, useState, type ReactNode } from "react";
import { usePoll } from "@/lib/hooks";
import type { Instrument } from "@/lib/types";

/** Shared bits for Simple mode: plain-English wording, bigger type, friendly cards. */

export const GROUPS: { label: string; flag: string; symbols: string[] }[] = [
  { label: "US companies", flag: "", symbols: ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "TSLA"] },
  { label: "UK companies", flag: "", symbols: ["SHEL.L", "AZN.L", "HSBA.L", "BP.L", "ULVR.L", "GSK.L"] },
  { label: "Indian companies", flag: "", symbols: ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS"] },
  { label: "Crypto (open 24/7)", flag: "", symbols: ["BTC-USD", "ETH-USD"] },
];

export const ROBOT_MARKETS: { key: string; label: string; flag: string; symbols: string[] }[] = [
  { key: "us", label: "US companies", flag: "", symbols: ["AAPL", "MSFT", "NVDA", "AMZN", "GOOGL", "META", "TSLA", "JPM"] },
  { key: "uk", label: "UK companies", flag: "", symbols: ["SHEL.L", "AZN.L", "HSBA.L", "ULVR.L", "BP.L", "GSK.L", "RIO.L", "ISF.L"] },
  { key: "in", label: "Indian companies", flag: "", symbols: ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "NIFTYBEES.NS"] },
  { key: "crypto", label: "Crypto (24/7)", flag: "", symbols: ["BTC-USD", "ETH-USD"] },
];

export const ROBOTS: { key: string; name: string; icon: string; what: string; when: string }[] = [
  { key: "trend", name: "Ride the trend", icon: "trendUp", what: "Buys a company once its price has started climbing steadily, and sells when the climb fades.",
    when: "Good when markets move in one direction for a while. Trades now and then." },
  { key: "momentum", name: "Follow the speed", icon: "zap", what: "Buys companies that are rising fast with lots of people trading them, and sells when they slow down.",
    when: "Busier. Can catch big moves, but also jumps in late sometimes." },
  { key: "mean_reversion", name: "Buy the dip", icon: "cart", what: "Buys a company after its price has dropped more than usual, expecting it to bounce back, and sells once it does.",
    when: "Good in calm, sideways markets. Risky if a price keeps falling." },
  { key: "breakout", name: "Breakout hunter", icon: "layers", what: "Buys when a price pushes above its highest point of the last few weeks, hoping it keeps going.",
    when: "Trades rarely, but goes for big moves." },
];

export const CAREFUL: { key: string; label: string; risk: number; maxPos: number; maxOrder: number; text: string }[] = [
  { key: "careful", label: "Careful", risk: 0.5, maxPos: 3, maxOrder: 25, text: "Risks about 0.5% of your money per trade, holds up to 3 companies, up to 25% of your money in each" },
  { key: "normal", label: "Normal", risk: 1, maxPos: 5, maxOrder: 18, text: "Risks about 1% per trade, holds up to 5 companies, up to 18% in each" },
  { key: "bold", label: "Bold", risk: 2, maxPos: 8, maxOrder: 11, text: "Risks about 2% per trade, holds up to 8 companies, up to 11% in each" },
];

export function robotName(strategy: string): string {
  return ROBOTS.find((r) => r.key === strategy)?.name || strategy;
}

export function SCard({ title, right, children, className = "" }: { title?: ReactNode; right?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={`s-card ${className}`}>
      {title !== undefined && <div className="flex items-center justify-between mb-3"><h2 className="text-[16px] font-semibold">{title}</h2>{right}</div>}
      {children}
    </section>
  );
}

/** A card that folds away to one line. Starts folded; the choice is remembered in this browser. */
export function FoldCard({ id, title, count, summary, children }:
  { id: string; title: ReactNode; count?: number; summary?: ReactNode; children: ReactNode }) {
  const key = `pt_fold_${id}`;
  const [open, setOpen] = useState(false);
  useEffect(() => { try { setOpen(localStorage.getItem(key) === "1"); } catch {} }, [key]);
  const toggle = () => { const v = !open; setOpen(v); try { localStorage.setItem(key, v ? "1" : "0"); } catch {} };
  return (
    <section className="s-card !py-0">
      <button onClick={toggle} aria-expanded={open} className="fold-h w-full flex items-center gap-3 py-4 text-left">
        <h2 className="text-[16px] font-semibold">{title}</h2>
        {count !== undefined && <span className="num text-[12px] text-dim border border-line2 rounded-full px-2 py-0.5">{count}</span>}
        {!open && summary && <span className="text-dim text-[13px] truncate min-w-0">{summary}</span>}
        <span className="ml-auto shrink-0 flex items-center gap-2 text-[13px] text-acc">
          {open ? "Hide" : "Show"}
          <span className="fold-chev" data-open={open}>▾</span>
        </span>
      </button>
      {open && <div className="reveal pb-5">{children}</div>}
    </section>
  );
}

export function Hint({ children }: { children: ReactNode }) {
  return <p className="text-dim text-[13px] leading-relaxed">{children}</p>;
}

/** Symbol -> company name, from the instrument list (one request, cached for the page). */
export function useNames(): Record<string, string> {
  const { data } = usePoll<Instrument[]>("/api/market/instruments?limit=100", 0);
  const m: Record<string, string> = {};
  data?.forEach((i) => { m[i.symbol] = shortName(i.name); });
  return m;
}

export function shortName(n: string): string {
  return n.replace(/,? (Inc\.?|Corporation|Corp\.?|plc|PLC|Limited|Ltd\.?|Holdings|Group|Company|Co\.)$/i, "").replace(/\.$/, "");
}

/** Money in the stock's own currency, with pence shown as pounds. */
export function localMoney(v: number | null | undefined, ccy?: string | null): string {
  if (v === null || v === undefined || !isFinite(v)) return "—";
  let val = v, sym = "$";
  if (ccy === "GBp") { val = v / 100; sym = "£"; } else if (ccy === "GBP") sym = "£"; else if (ccy === "INR") sym = "₹";
  return `${val < 0 ? "-" : ""}${sym}${Math.abs(val).toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
}

export function majorCcy(ccy?: string | null): "USD" | "GBP" | "INR" {
  return ccy === "GBp" || ccy === "GBP" ? "GBP" : ccy === "INR" ? "INR" : "USD";
}

export const CCY_SIGN = { USD: "$", GBP: "£", INR: "₹" } as const;

export function marketWord(hours?: string): string {
  return hours === "NYSE" ? "US stock market" : hours === "LSE" ? "London stock market" : hours === "NSE" ? "Indian stock market"
    : hours === "24x7" ? "crypto market" : "market";
}

export function opensText(hours?: string): string {
  return hours === "NYSE" ? "Open weekdays, around 2:30pm to 9pm UK time"
    : hours === "LSE" ? "Open weekdays, 8am to 4:30pm UK time"
    : hours === "NSE" ? "Open weekdays, 9:15am to 3:30pm India time (around 3:45am to 10am UK time)"
    : "Always open";
}

export function plainReason(r: string | null | undefined): string {
  if (!r) return "";
  if (r.includes("insufficient buying power")) return "You don't have enough cash for that. Try a smaller amount.";
  if (r.includes("whole shares")) return "Shares can only be bought whole (no fractions) for this company.";
  if (r.includes("market is closed")) return "The market is closed right now.";
  if (r.includes("cannot short") || r.includes("can sell at most")) return "You can't sell more than you own.";
  if (r.includes("minutes old") || r.includes("no market data")) return "We couldn't get a fresh price right now. Try again in a minute.";
  return r;
}
