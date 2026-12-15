"use client";

import { useEffect, useRef, useState } from "react";
import { ColorType, LineSeries, createChart, type UTCTimestamp } from "lightweight-charts";
import { api } from "@/lib/api";
import { usePoll } from "@/lib/hooks";
import { money, pct, tone } from "@/lib/format";
import { cmoney, useDisplayCcy } from "@/lib/ccy";
import type { Bar, Summary } from "@/lib/types";
import { PositionsTable } from "@/components/Trading";
import { Empty, Panel, Stat } from "@/components/ui";

const BENCH = [["SPY", "S&P 500 (SPY)"], ["QQQ", "NASDAQ 100 (QQQ)"], ["^FTSE", "FTSE 100"], ["^NSEI", "NIFTY 50"]] as const;

function Bars({ data }: { data: Record<string, number> }) {
  const total = Object.values(data).reduce((a, b) => a + b, 0);
  const rows = Object.entries(data).sort((a, b) => b[1] - a[1]);
  if (!rows.length) return <Empty>No exposure.</Empty>;
  return (
    <div className="p-2 space-y-1.5">
      {rows.map(([k, v]) => (
        <div key={k} className="flex items-center gap-2">
          <span className="w-[140px] truncate text-dim">{k}</span>
          <div className="flex-1 h-2.5 bg-panel2"><div className="h-2.5 bg-acc" style={{ width: `${v / total * 100}%` }} /></div>
          <span className="num w-14 text-right">{(v / total * 100).toFixed(1)}%</span>
          <span className="num w-24 text-right text-dim">{money(v)}</span>
        </div>
      ))}
    </div>
  );
}

function EquityChart({ bench }: { bench: string }) {
  const { data: curve } = usePoll<{ time: number; equity: number; priced_ok: boolean }[]>("/api/portfolio/equity-curve", 60000);
  const [bars, setBars] = useState<Bar[]>([]);
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => { api<{ bars: Bar[] }>(`/api/market/history?symbol=${encodeURIComponent(bench)}&interval=1d`).then((h) => setBars(h.bars)).catch(() => setBars([])); }, [bench]);
  useEffect(() => {
    if (!host.current || !curve?.length) return;
    const chart = createChart(host.current, { autoSize: true, layout: { background: { type: ColorType.Solid, color: "#0d1117" }, textColor: "#8592a3", fontSize: 11 },
      grid: { vertLines: { color: "#141a22" }, horzLines: { color: "#141a22" } }, rightPriceScale: { borderColor: "#1f2733" }, timeScale: { borderColor: "#1f2733", timeVisible: true } });
    const base = curve[0].equity;
    const eq = chart.addSeries(LineSeries, { color: "#86a9d9", lineWidth: 2, title: "Portfolio %", priceFormat: { type: "custom", formatter: (v: number) => v.toFixed(2) + "%" } });
    const seen = new Set<number>();
    eq.setData(curve.filter((p) => !seen.has(p.time) && seen.add(p.time)).map((p) => ({ time: p.time as UTCTimestamp, value: (p.equity / base - 1) * 100 })));
    const start = curve[0].time;
    const b = bars.filter((x) => x.time >= start - 86400 * 4);
    if (b.length) {
      const s = chart.addSeries(LineSeries, { color: "#f0b90b", lineWidth: 1, title: bench });
      s.setData(b.map((x) => ({ time: x.time as UTCTimestamp, value: (x.close / b[0].close - 1) * 100 })));
    }
    chart.timeScale().fitContent();
    return () => chart.remove();
  }, [curve, bars, bench]);
  if (!curve?.length) return <Empty>The equity curve builds up from snapshots taken every 5 minutes while the backend runs.</Empty>;
  return <div ref={host} className="h-[260px]" />;
}

export default function Portfolio() {
  const { data: s, reload } = usePoll<Summary>("/api/account/summary", 10000);
  const [ccy] = useDisplayCcy();
  const M = (v: number | null | undefined, sign = false) => cmoney(v, ccy, s?.fx, sign);
  const [bench, setBench] = useState("SPY");
  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className="col-span-12" title={`Account${ccy !== "USD" ? ` (shown in ${ccy}, held in USD)` : " (USD)"}`} right={!s?.priced_ok && s ? <span className="text-warn">Some positions have no current price and are marked at cost</span> : null}>
        <div className="grid grid-cols-6 border-b border-line">
          <Stat label="Total equity" value={M(s?.equity)} />
          <Stat label="Available cash" value={M(s?.cash)} />
          <Stat label="Invested capital" value={M(s?.invested_capital)} sub={`gross exposure ${M(s?.gross_exposure)}`} />
          <Stat label="Buying power" value={M(s?.buying_power)} sub={s?.margin_enabled ? `margin req ${M(s?.margin_requirement)}` : "cash account"} />
          <Stat label="Reserved for orders" value={M(s?.reserved_for_orders)} />
          <Stat label="Commissions paid" value={M(s?.commissions_paid)} />
        </div>
        <div className="grid grid-cols-6">
          <Stat label="Unrealised P&L" value={M(s?.unrealized_pnl, true)} cls={tone(s?.unrealized_pnl)} />
          <Stat label="Realised P&L (gross)" value={M(s?.realized_pnl_gross, true)} cls={tone(s?.realized_pnl_gross)} />
          <Stat label="Realised P&L (net)" value={M(s?.realized_pnl_net, true)} cls={tone(s?.realized_pnl_net)} />
          <Stat label="Daily P&L" value={M(s?.daily_pnl, true)} cls={tone(s?.daily_pnl)} sub="vs equity at 00:00 UTC" />
          <Stat label="Total P&L" value={M(s?.total_pnl, true)} cls={tone(s?.total_pnl)} />
          <Stat label="Return" value={pct(s?.total_return_pct)} cls={tone(s?.total_return_pct)} sub={`from ${M(s?.starting_cash)}`} />
        </div>
      </Panel>
      <Panel className="col-span-8" title="Equity curve vs benchmark (% since first snapshot)" right={
        <select className="inp !py-0" value={bench} onChange={(e) => setBench(e.target.value)}>{BENCH.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>}>
        <EquityChart bench={bench} />
      </Panel>
      <div className="col-span-4 flex flex-col gap-2">
        <Panel title="Allocation by asset class"><Bars data={s?.allocation_by_class || {}} /></Panel>
        <Panel title="Allocation by sector"><Bars data={s?.allocation_by_sector || {}} /></Panel>
      </div>
      <Panel className="col-span-12" title="Positions" bodyClass="overflow-auto"><PositionsTable summary={s} onAction={reload} /></Panel>
    </div>
  );
}
