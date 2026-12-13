"use client";

import { useEffect, useRef } from "react";
import { AreaSeries, ColorType, LineSeries, createChart, type UTCTimestamp } from "lightweight-charts";

export type Pt = { time: number; value: number };

/** Small line/area chart. `series` can hold several lines; `area` fills the first one. */
export default function MiniChart({ series, height = 220, area = false, pct = false }:
  { series: { name: string; color: string; data: Pt[] }[]; height?: number; area?: boolean; pct?: boolean }) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!host.current) return;
    const chart = createChart(host.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: "#0d1117" }, textColor: "#8592a3", fontSize: 10.5 },
      grid: { vertLines: { color: "#141a22" }, horzLines: { color: "#141a22" } },
      rightPriceScale: { borderColor: "#1f2733" }, timeScale: { borderColor: "#1f2733" },
    });
    const fmt = pct ? { type: "custom" as const, formatter: (v: number) => v.toFixed(2) + "%" } : undefined;
    series.forEach((s, i) => {
      const clean = dedupe(s.data);
      if (!clean.length) return;
      const ser = area && i === 0
        ? chart.addSeries(AreaSeries, { lineColor: s.color, topColor: s.color + "40", bottomColor: s.color + "00", lineWidth: 2, title: s.name, ...(fmt ? { priceFormat: fmt } : {}) })
        : chart.addSeries(LineSeries, { color: s.color, lineWidth: i === 0 ? 2 : 1, title: s.name, ...(fmt ? { priceFormat: fmt } : {}) });
      ser.setData(clean.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
    });
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [series, area, pct]);
  return <div ref={host} style={{ height }} />;
}

function dedupe(d: Pt[]): Pt[] {
  const out: Pt[] = [];
  [...d].sort((a, b) => a.time - b.time).forEach((p) => {
    if (out.length && out[out.length - 1].time === p.time) out[out.length - 1] = p;
    else out.push(p);
  });
  return out;
}
