"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AreaSeries, BarSeries, CandlestickSeries, ColorType, CrosshairMode, HistogramSeries, LineSeries, LineStyle,
  createChart, createSeriesMarkers, type IChartApi, type ISeriesApi, type SeriesMarker, type Time, type UTCTimestamp,
} from "lightweight-charts";
import { api } from "@/lib/api";
import type { Bar } from "@/lib/types";
import { StatusBadge } from "./ui";
import { chartColors, useTheme } from "@/lib/theme";

const INTERVALS = ["1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1M"] as const;
const TYPES = ["candles", "ohlc", "line", "area"] as const;
const IND = ["SMA", "EMA", "BB", "VWAP", "RSI", "MACD", "ATR", "STOCH", "ADX", "OBV"] as const;
const COLORS = ["#86a9d9", "#f0b90b", "#b77cff", "#22c3e6", "#ff7f50", "#9acd32", "#e88cc8", "#cfd6df"];
const UP = "#16c784", DOWN = "#ea3943";

type Drawings = { hlines: number[]; trends: { t1: number; p1: number; t2: number; p2: number }[]; marks: { time: number; price: number; type: "entry" | "exit" }[] };
type Layout = { interval: string; ctype: string; inds: string[]; params: Record<string, Record<string, number>>; volume: boolean; drawings: Drawings };
type IndSeries = Record<string, { pane: "price" | "sub"; lines: Record<string, { time: number; value: number }[]> }>;

const DEFAULT: Layout = { interval: "1d", ctype: "candles", inds: ["SMA", "EMA"], params: {}, volume: true, drawings: { hlines: [], trends: [], marks: [] } };

export default function ChartWorkspace({ symbol, tall = false }: { symbol: string; tall?: boolean }) {
  const [layout, setLayout] = useState<Layout>(DEFAULT);
  const [bars, setBars] = useState<Bar[]>([]);
  const [meta, setMeta] = useState<{ status: string; source: string; note?: string | null; error?: string }>({ status: "", source: "" });
  const [ind, setInd] = useState<IndSeries>({});
  const [compare, setCompare] = useState("");
  const [cmpBars, setCmpBars] = useState<Bar[]>([]);
  const [mode, setMode] = useState<null | "hline" | "trend" | "entry" | "exit">(null);
  const [pending, setPending] = useState<{ t: number; p: number } | null>(null);
  const [fills, setFills] = useState<{ time: string; side: string; price: number; quantity: number }[]>([]);
  const [saved, setSaved] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const mainRef = useRef<ISeriesApi<any> | null>(null);

  // load saved layout per symbol
  useEffect(() => {
    let off = false;
    api<{ config: Layout | null }>(`/api/market/layouts/${encodeURIComponent(symbol)}`)
      .then((r) => { if (!off) setLayout({ ...DEFAULT, ...(r.config || {}), drawings: { ...DEFAULT.drawings, ...(r.config?.drawings || {}) } }); })
      .catch(() => setLayout(DEFAULT));
    setCompare(""); setCmpBars([]); setMode(null); setPending(null);
    return () => { off = true; };
  }, [symbol]);

  // price history + indicators
  useEffect(() => {
    let off = false;
    setLoading(true);
    api<{ bars: Bar[]; status: string; source: string; note?: string; error?: string }>(`/api/market/history?symbol=${encodeURIComponent(symbol)}&interval=${layout.interval}`)
      .then((h) => { if (!off) { setBars(h.bars); setMeta({ status: h.status, source: h.source, note: h.note, error: h.error }); } })
      .catch((e) => { if (!off) { setBars([]); setMeta({ status: "UNAVAILABLE", source: "", error: e.message }); } })
      .finally(() => !off && setLoading(false));
    return () => { off = true; };
  }, [symbol, layout.interval]);

  const indKey = layout.inds.join(",") + JSON.stringify(layout.params);
  useEffect(() => {
    if (!layout.inds.length || !bars.length) { setInd({}); return; }
    let off = false;
    api<{ series: IndSeries }>("/api/market/indicators", { method: "POST", body: {
      symbol, interval: layout.interval, indicators: layout.inds.map((n) => ({ name: n, params: layout.params[n] || {} })),
    } }).then((r) => !off && setInd(r.series)).catch(() => !off && setInd({}));
    return () => { off = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [symbol, layout.interval, indKey, bars.length]);

  useEffect(() => {
    if (!compare) { setCmpBars([]); return; }
    api<{ bars: Bar[] }>(`/api/market/history?symbol=${encodeURIComponent(compare)}&interval=${layout.interval}`)
      .then((h) => setCmpBars(h.bars)).catch(() => setCmpBars([]));
  }, [compare, layout.interval]);

  useEffect(() => {
    api<any[]>("/api/executions?limit=500").then((r) => setFills(r.filter((x) => x.symbol === symbol))).catch(() => {});
  }, [symbol]);

  const snap = useCallback((t: number) => {
    // nearest bar time at or before t
    let lo = 0, hi = bars.length - 1, ans = bars[0]?.time;
    while (lo <= hi) { const m = (lo + hi) >> 1; if (bars[m].time <= t) { ans = bars[m].time; lo = m + 1; } else hi = m - 1; }
    return ans;
  }, [bars]);

  // ---------- render chart ----------
  const [theme] = useTheme();
  const modeRef = useRef(mode); modeRef.current = mode;
  const pendRef = useRef(pending); pendRef.current = pending;

  useEffect(() => {
    if (!host.current) return;
    chartRef.current?.remove();
    const cc = chartColors();
    const chart = createChart(host.current, {
      autoSize: true,
      layout: { background: { type: ColorType.Solid, color: cc.bg }, textColor: cc.text, fontSize: 11,
        fontFamily: "JetBrains Mono, Consolas, monospace", panes: { separatorColor: cc.border, enableResize: true } },
      grid: { vertLines: { color: cc.grid }, horzLines: { color: cc.grid } },
      crosshair: { mode: CrosshairMode.Normal },
      rightPriceScale: { borderColor: cc.border },
      timeScale: { borderColor: cc.border, timeVisible: !["1d", "1w", "1M"].includes(layout.interval), secondsVisible: false },
    });
    chartRef.current = chart;
    if (!bars.length) return;

    const comparing = compare && cmpBars.length;
    let main: ISeriesApi<any>;
    if (comparing) {
      const base = bars[0].close;
      main = chart.addSeries(LineSeries, { color: COLORS[0], lineWidth: 2, title: symbol, priceFormat: { type: "custom", formatter: (v: number) => v.toFixed(2) + "%" } });
      main.setData(bars.map((b) => ({ time: b.time as UTCTimestamp, value: (b.close / base - 1) * 100 })));
      const first = cmpBars.find((b) => b.time >= bars[0].time) || cmpBars[0];
      const c = chart.addSeries(LineSeries, { color: COLORS[1], lineWidth: 2, title: compare });
      c.setData(cmpBars.filter((b) => b.time >= first.time).map((b) => ({ time: b.time as UTCTimestamp, value: (b.close / first.close - 1) * 100 })));
    } else if (layout.ctype === "candles" || layout.ctype === "ohlc") {
      main = chart.addSeries(layout.ctype === "candles" ? CandlestickSeries : BarSeries,
        layout.ctype === "candles" ? { upColor: UP, downColor: DOWN, wickUpColor: UP, wickDownColor: DOWN, borderVisible: false } : { upColor: UP, downColor: DOWN });
      main.setData(bars.map((b) => ({ time: b.time as UTCTimestamp, open: b.open, high: b.high, low: b.low, close: b.close })));
    } else {
      main = chart.addSeries(layout.ctype === "area" ? AreaSeries : LineSeries,
        layout.ctype === "area" ? { lineColor: COLORS[0], topColor: "rgba(61,139,253,.25)", bottomColor: "rgba(61,139,253,0)", lineWidth: 2 } : { color: COLORS[0], lineWidth: 2 });
      main.setData(bars.map((b) => ({ time: b.time as UTCTimestamp, value: b.close })));
    }
    mainRef.current = main;

    if (layout.volume && !comparing) {
      const v = chart.addSeries(HistogramSeries, { priceScaleId: "vol", priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false });
      v.priceScale().applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
      v.setData(bars.map((b) => ({ time: b.time as UTCTimestamp, value: b.volume, color: b.close >= b.open ? "rgba(22,199,132,.35)" : "rgba(234,57,67,.35)" })));
    }

    // indicators
    let ci = 1, pane = 0;
    for (const [, spec] of Object.entries(ind)) {
      const target = spec.pane === "price" ? 0 : ++pane;
      if (comparing && spec.pane === "price") continue;
      for (const [name, pts] of Object.entries(spec.lines)) {
        const color = COLORS[ci++ % COLORS.length];
        if (name === "Hist") {
          const h = chart.addSeries(HistogramSeries, { priceLineVisible: false, lastValueVisible: false, title: name }, target);
          h.setData(pts.map((p) => ({ time: p.time as UTCTimestamp, value: p.value, color: p.value >= 0 ? "rgba(22,199,132,.6)" : "rgba(234,57,67,.6)" })));
        } else {
          const s = chart.addSeries(LineSeries, { color, lineWidth: 1, priceLineVisible: false, lastValueVisible: true, title: name,
            lineStyle: name.startsWith("BB") && name !== "BB mid" ? LineStyle.Dashed : LineStyle.Solid }, target);
          s.setData(pts.map((p) => ({ time: p.time as UTCTimestamp, value: p.value })));
          if (name === "RSI") { s.createPriceLine({ price: 70, color: "#56627a", lineStyle: LineStyle.Dotted, lineWidth: 1, axisLabelVisible: false, title: "" });
            s.createPriceLine({ price: 30, color: "#56627a", lineStyle: LineStyle.Dotted, lineWidth: 1, axisLabelVisible: false, title: "" }); }
        }
      }
    }
    const panes = chart.panes();
    panes.forEach((p, i) => p.setStretchFactor(i === 0 ? Math.max(3, panes.length + 1) : 1));

    if (!comparing) {
      // drawings
      layout.drawings.hlines.forEach((p) => main.createPriceLine({ price: p, color: "#f0b90b", lineWidth: 1, lineStyle: LineStyle.Dashed, axisLabelVisible: true, title: "S/R" }));
      layout.drawings.trends.forEach((t) => {
        const s = chart.addSeries(LineSeries, { color: "#22c3e6", lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
        const a = { time: t.t1 as UTCTimestamp, value: t.p1 }, b = { time: t.t2 as UTCTimestamp, value: t.p2 };
        s.setData(t.t1 < t.t2 ? [a, b] : t.t1 > t.t2 ? [b, a] : [a]);
      });
      // markers: real paper fills + manual entry/exit notes
      const mk: SeriesMarker<Time>[] = [];
      fills.forEach((f) => {
        const t = snap(Math.floor(new Date(f.time).getTime() / 1000));
        if (t !== undefined) mk.push({ time: t as UTCTimestamp, position: f.side === "BUY" ? "belowBar" : "aboveBar", color: f.side === "BUY" ? UP : DOWN,
          shape: f.side === "BUY" ? "arrowUp" : "arrowDown", text: `${f.side === "BUY" ? "B" : "S"} ${f.quantity}@${f.price.toFixed(2)}` });
      });
      layout.drawings.marks.forEach((m) => mk.push({ time: m.time as UTCTimestamp, position: m.type === "entry" ? "belowBar" : "aboveBar",
        color: m.type === "entry" ? "#86a9d9" : "#f0b90b", shape: "circle", text: m.type === "entry" ? "ENTRY" : "EXIT" }));
      mk.sort((a, b) => (a.time as number) - (b.time as number));
      createSeriesMarkers(main, mk);
    }

    chart.subscribeClick((param) => {
      const m = modeRef.current;
      if (!m || !param.point || param.time === undefined || !mainRef.current) return;
      const price = mainRef.current.coordinateToPrice(param.point.y);
      if (price === null) return;
      const t = param.time as number, p = Number(price.toFixed(4));
      if (m === "hline") setLayout((L) => ({ ...L, drawings: { ...L.drawings, hlines: [...L.drawings.hlines, p] } }));
      else if (m === "entry" || m === "exit") setLayout((L) => ({ ...L, drawings: { ...L.drawings, marks: [...L.drawings.marks, { time: t, price: p, type: m }] } }));
      else if (m === "trend") {
        const pd = pendRef.current;
        if (!pd) setPending({ t, p });
        else { setLayout((L) => ({ ...L, drawings: { ...L.drawings, trends: [...L.drawings.trends, { t1: pd.t, p1: pd.p, t2: t, p2: p }] } })); setPending(null); }
      }
    });
    chart.timeScale().fitContent();
    return () => { chart.remove(); chartRef.current = null; };
  }, [bars, ind, layout.ctype, layout.volume, layout.drawings, layout.interval, compare, cmpBars, fills, snap, symbol, theme]);

  const toggleInd = (n: string) => setLayout((L) => ({ ...L, inds: L.inds.includes(n) ? L.inds.filter((x) => x !== n) : [...L.inds, n] }));
  const save = async () => {
    try { await api(`/api/market/layouts/${encodeURIComponent(symbol)}`, { method: "PUT", body: { config: layout } }); setSaved("saved"); }
    catch (e: any) { setSaved(e.message); }
    setTimeout(() => setSaved(""), 2000);
  };
  const last = bars[bars.length - 1];
  const ohlc = useMemo(() => last ? `O ${last.open.toFixed(2)}  H ${last.high.toFixed(2)}  L ${last.low.toFixed(2)}  C ${last.close.toFixed(2)}` : "", [last]);

  return (
    <div className="flex flex-col h-full min-h-0">
      <div className="flex flex-wrap items-center gap-1 px-2 py-1 border-b border-line text-[12px]">
        {INTERVALS.map((i) => <button key={i} onClick={() => setLayout((L) => ({ ...L, interval: i }))}
          className={`num px-1.5 py-0.5 ${layout.interval === i ? "bg-navy text-txt" : "text-dim hover:text-txt"}`}>{i}</button>)}
        <span className="w-px h-4 bg-line mx-1" />
        {TYPES.map((t) => <button key={t} onClick={() => setLayout((L) => ({ ...L, ctype: t }))}
          className={`px-1.5 py-0.5 uppercase ${layout.ctype === t ? "bg-navy text-txt" : "text-dim hover:text-txt"}`}>{t}</button>)}
        <button onClick={() => setLayout((L) => ({ ...L, volume: !L.volume }))} className={`px-1.5 py-0.5 ${layout.volume ? "text-txt" : "text-faint"}`}>VOL</button>
        <span className="w-px h-4 bg-line mx-1" />
        {IND.map((n) => <button key={n} onClick={() => toggleInd(n)} className={`num px-1.5 py-0.5 ${layout.inds.includes(n) ? "bg-acc/20 text-acc" : "text-dim hover:text-txt"}`}>{n}</button>)}
      </div>
      <div className="flex flex-wrap items-center gap-1 px-2 py-1 border-b border-line text-[12px]">
        <span className="lbl mr-1">Draw</span>
        {([["hline", "S/R level"], ["trend", "Trendline"], ["entry", "Entry mark"], ["exit", "Exit mark"]] as const).map(([k, l]) =>
          <button key={k} onClick={() => { setMode(mode === k ? null : k); setPending(null); }} className={`px-1.5 py-0.5 ${mode === k ? "bg-warn/20 text-warn" : "text-dim hover:text-txt"}`}>{l}</button>)}
        <button className="px-1.5 py-0.5 text-dim hover:text-down" onClick={() => setLayout((L) => ({ ...L, drawings: { hlines: [], trends: [], marks: [] } }))}>Clear</button>
        <button className="px-1.5 py-0.5 text-dim hover:text-txt" onClick={save}>Save layout</button>
        {saved && <span className="text-up">{saved}</span>}
        {mode && <span className="text-warn ml-1">{mode === "trend" ? (pending ? "click the second point" : "click the first point") : "click on the chart"}</span>}
        <span className="w-px h-4 bg-line mx-1" />
        <span className="lbl">Compare</span>
        <input className="inp !py-0.5 w-24 num uppercase" placeholder="e.g. SPY" defaultValue={compare}
          onKeyDown={(e) => { if (e.key === "Enter") setCompare((e.target as HTMLInputElement).value.trim().toUpperCase()); }} />
        {compare && <button className="text-faint hover:text-down" onClick={() => setCompare("")}>✕ {compare}</button>}
        <span className="flex-1" />
        <span className="num text-dim">{ohlc}</span>
        {meta.status && <StatusBadge status={meta.status} source={meta.source} />}
      </div>
      <div className="relative flex-1 min-h-0" style={{ minHeight: tall ? 520 : 380 }}>
        <div ref={host} className="absolute inset-0" />
        {!loading && !bars.length && (
          <div className="absolute inset-0 flex items-center justify-center text-center text-dim p-6">
            <div>No price history available for {symbol} at {layout.interval}.<br />
              <span className="text-faint text-[12px]">{meta.error || "The data provider returned nothing. Nothing is shown rather than made-up data."}</span></div>
          </div>
        )}
        {meta.note && <div className="absolute left-2 top-1 text-[11px] text-faint">{meta.note}</div>}
      </div>
    </div>
  );
}
