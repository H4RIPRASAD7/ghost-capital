"use client";

import { useEffect, useState } from "react";
import { money } from "./format";

export type Ccy = "USD" | "GBP" | "INR";
export const CCYS: Ccy[] = ["USD", "GBP", "INR"];
export const SYMBOL: Record<string, string> = { USD: "$", GBP: "£", GBp: "p", INR: "₹" };
type Fx = Record<string, { usd_per_unit: number | null }> | undefined;
const KEY = "pt_display_ccy";

/** Display currency for account totals (the account itself is kept in USD). */
export function useDisplayCcy(): [Ccy, (c: Ccy) => void] {
  const [c, setC] = useState<Ccy>("USD");
  useEffect(() => {
    try { const v = localStorage.getItem(KEY) as Ccy | null; if (v && CCYS.includes(v)) setC(v); } catch {}
    const on = (e: Event) => setC((e as CustomEvent).detail);
    window.addEventListener("pt-ccy", on);
    return () => window.removeEventListener("pt-ccy", on);
  }, []);
  const set = (v: Ccy) => { try { localStorage.setItem(KEY, v); } catch {} window.dispatchEvent(new CustomEvent("pt-ccy", { detail: v })); };
  return [c, set];
}

export function conv(usd: number | null | undefined, ccy: Ccy, fx: Fx): number | null {
  if (usd === null || usd === undefined) return null;
  if (ccy === "USD") return usd;
  const r = fx?.[ccy]?.usd_per_unit;
  return r ? usd / r : null;
}

/** Format a USD amount in the chosen display currency; falls back to USD if no rate is available. */
export function cmoney(usd: number | null | undefined, ccy: Ccy, fx: Fx, sign = false): string {
  const v = conv(usd, ccy, fx);
  if (v === null) return money(usd, sign);
  const s = money(v, sign);
  return SYMBOL[ccy] === "$" ? s : s.replace("$", SYMBOL[ccy]);
}

/** Local-currency price label, e.g. 2,512.00p or ₹4,120.50 */
export function localPx(v: number | null | undefined, ccy: string | undefined, digits = 2): string {
  if (v === null || v === undefined) return "—";
  const n = v.toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  if (ccy === "GBp") return n + "p";
  return (SYMBOL[ccy || "USD"] ?? (ccy + " ")) + n;
}
