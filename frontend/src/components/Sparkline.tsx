"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

const cache = new Map<string, number[]>();

/** Last ~30 daily closes for a symbol (cached for the page). */
export function useCloses(symbol: string, days = 30): number[] | null {
  const [v, setV] = useState<number[] | null>(cache.get(symbol) || null);
  useEffect(() => {
    if (cache.has(symbol)) { setV(cache.get(symbol)!); return; }
    let alive = true;
    api<{ bars: { close: number }[] }>(`/api/market/history?symbol=${encodeURIComponent(symbol)}&interval=1d`)
      .then((h) => { const c = (h.bars || []).slice(-days).map((b) => b.close); cache.set(symbol, c); if (alive) setV(c); })
      .catch(() => {});
    return () => { alive = false; };
  }, [symbol, days]);
  return v;
}

/** Tiny trend line, green if up over the period, red if down. */
export default function Sparkline({ symbol, width = 96, height = 30 }: { symbol: string; width?: number; height?: number }) {
  const v = useCloses(symbol);
  if (!v || v.length < 2) return <span className="inline-block skel" style={{ width, height: height - 10 }} />;
  const lo = Math.min(...v), hi = Math.max(...v), span = hi - lo || 1;
  const pts = v.map((y, i) => `${((i / (v.length - 1)) * (width - 2) + 1).toFixed(1)},${(height - 2 - ((y - lo) / span) * (height - 4)).toFixed(1)}`).join(" ");
  const up = v[v.length - 1] >= v[0];
  return (
    <svg width={width} height={height} className={up ? "text-up" : "text-down"} aria-label={`30-day trend ${up ? "up" : "down"}`}>
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}
