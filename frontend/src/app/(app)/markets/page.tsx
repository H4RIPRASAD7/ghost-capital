"use client";

import { useState } from "react";
import { usePoll, useQuotes } from "@/lib/hooks";
import type { Instrument } from "@/lib/types";
import { Panel, QuoteTable } from "@/components/ui";

const CLASSES = [["index", "Indices"], ["equity", "Equities"], ["etf", "ETFs"], ["commodity", "Commodities"], ["crypto", "Crypto"], ["fx", "FX"]] as const;

export default function Markets() {
  const { data: insts } = usePoll<Instrument[]>("/api/market/instruments?limit=100", 0);
  const [cls, setCls] = useState<string>("index");
  const list = (insts || []).filter((i) => i.asset_class === cls);
  const quotes = useQuotes(list.map((i) => i.symbol));
  const names = Object.fromEntries(list.map((i) => [i.symbol, i.name]));
  return (
    <div className="p-2">
      <Panel title={<span className="flex -my-1.5">{CLASSES.map(([k, l]) => <button key={k} className="tab" data-on={cls === k} onClick={() => setCls(k)}>{l}</button>)}</span>}
        right={<span className="text-faint">{list.length} instruments · click a row to chart and trade</span>}>
        <QuoteTable rows={list.map((i) => quotes[i.symbol] || ({ symbol: i.symbol, status: "UNAVAILABLE", source: "loading", last: null } as any))} names={names} />
      </Panel>
    </div>
  );
}
