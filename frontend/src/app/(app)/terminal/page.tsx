"use client";

import { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { api } from "@/lib/api";
import { usePoll, useQuotes } from "@/lib/hooks";
import { chg, pct, px, tone, vol } from "@/lib/format";
import type { Instrument, Order, Summary } from "@/lib/types";
import ChartWorkspace from "@/components/ChartWorkspace";
import { OrderTicket, OrdersTable, PositionsTable } from "@/components/Trading";
import { Panel, StatusBadge } from "@/components/ui";

function Terminal() {
  const sp = useSearchParams();
  const symbol = (sp.get("symbol") || "AAPL").toUpperCase();
  const quotes = useQuotes([symbol]);
  const q = quotes[symbol];
  const [inst, setInst] = useState<Instrument | null>(null);
  const [tab, setTab] = useState<"pos" | "open" | "all">("pos");
  const { data: summary, reload: reloadSummary } = usePoll<Summary>("/api/account/summary", 10000);
  const { data: open, reload: reloadOpen } = usePoll<Order[]>("/api/orders?status=open", 5000);
  const { data: all, reload: reloadAll } = usePoll<Order[]>("/api/orders?limit=100", 10000);
  const refresh = () => { reloadSummary(); reloadOpen(); reloadAll(); };

  useEffect(() => {
    api<Instrument[]>(`/api/market/instruments?q=${encodeURIComponent(symbol)}&limit=20`)
      .then((r) => setInst(r.find((i) => i.symbol === symbol) || null)).catch(() => setInst(null));
  }, [symbol]);

  return (
    <div className="p-2 flex flex-col gap-2 h-full min-h-[760px]">
      <div className="panel flex items-center gap-5 px-3 py-2">
        <div>
          <div className="num text-[16px] font-semibold">{symbol}</div>
          <div className="text-dim text-[12px] truncate max-w-[260px]">{inst?.name || q?.name || ""} {inst && <span className="text-faint">· {inst.exchange} · {inst.currency}</span>}</div>
        </div>
        <div className="num text-[22px]">{px(q?.last)}</div>
        <div className={`num text-[13px] ${tone(q?.change)}`}>{chg(q?.change, q?.last)} ({pct(q?.change_pct)})</div>
        <div className="grid grid-cols-4 gap-x-5 num text-[12px]">
          <span className="text-dim">High <span className="text-txt">{px(q?.day_high)}</span></span>
          <span className="text-dim">Low <span className="text-txt">{px(q?.day_low)}</span></span>
          <span className="text-dim">Prev <span className="text-txt">{px(q?.prev_close)}</span></span>
          <span className="text-dim">Vol <span className="text-txt">{vol(q?.volume)}</span></span>
        </div>
        <div className="flex-1" />
        <StatusBadge status={q?.status} source={q?.source} asOf={q?.as_of} />
        <span className="text-faint text-[11.5px]">{q?.source}{q?.as_of ? ` · ${new Date(q.as_of).toLocaleTimeString()}` : ""}</span>
        {inst && !inst.tradable && <span className="border border-line2 text-faint num text-[11px] px-1">VIEW ONLY</span>}
      </div>
      <div className="flex gap-2 flex-1 min-h-0">
        <Panel className="flex-1 min-w-0" bodyClass="flex flex-col"><ChartWorkspace symbol={symbol} /></Panel>
        <Panel className="w-[300px] shrink-0" title="Order ticket" right={<span className="text-warn num text-[11px]">PAPER</span>} bodyClass="overflow-auto">
          <OrderTicket symbol={symbol} quote={q} inst={inst} summary={summary} onPlaced={refresh} />
        </Panel>
      </div>
      <Panel className="h-[230px] shrink-0" title={
        <span className="flex -my-1.5">
          <button className="tab" data-on={tab === "pos"} onClick={() => setTab("pos")}>Positions ({summary?.positions.length ?? 0})</button>
          <button className="tab" data-on={tab === "open"} onClick={() => setTab("open")}>Working orders ({open?.length ?? 0})</button>
          <button className="tab" data-on={tab === "all"} onClick={() => setTab("all")}>Order history</button>
        </span>} bodyClass="overflow-auto">
        {tab === "pos" && <PositionsTable summary={summary} onAction={refresh} />}
        {tab === "open" && <OrdersTable orders={open} onAction={refresh} />}
        {tab === "all" && <OrdersTable orders={all} onAction={refresh} />}
      </Panel>
    </div>
  );
}

export default function Page() {
  return <Suspense><Terminal /></Suspense>;
}
