"use client";

import Link from "next/link";
import { usePoll } from "@/lib/hooks";
import { money, pct, tone } from "@/lib/format";
import { cmoney, useDisplayCcy } from "@/lib/ccy";
import type { Quote, Summary } from "@/lib/types";
import { Panel, QuoteTable, Stat } from "@/components/ui";

type Overview = {
  groups: Record<string, (Quote & { name: string })[]>;
  sectors: { symbol: string; sector: string; change_pct: number | null; status: string }[];
  heatmap: { symbol: string; name: string; sector: string; change_pct: number | null; status: string }[];
  breadth: { universe: string; priced: number; advancers: number; decliners: number; unchanged: number };
};

function heat(v: number | null) {
  if (v === null) return "#1a2029";
  const a = Math.min(Math.abs(v) / 3, 1);
  return v >= 0 ? `rgba(22,199,132,${0.15 + a * 0.6})` : `rgba(234,57,67,${0.15 + a * 0.6})`;
}

export default function Dashboard() {
  const { data, error } = usePoll<Overview>("/api/market/overview", 20000);
  const { data: acct } = usePoll<Summary>("/api/account/summary", 15000);
  const [ccy] = useDisplayCcy();
  const M = (v: number | null | undefined, sign = false) => cmoney(v, ccy, acct?.fx, sign);
  const sectors = [...(data?.sectors || [])].sort((a, b) => (b.change_pct ?? -99) - (a.change_pct ?? -99));
  const maxAbs = Math.max(0.5, ...sectors.map((s) => Math.abs(s.change_pct ?? 0)));
  const bySector: Record<string, Overview["heatmap"]> = {};
  data?.heatmap.forEach((h) => { (bySector[h.sector] ||= []).push(h); });
  const b = data?.breadth;

  return (
    <div className="p-2 grid grid-cols-12 gap-2">
      <Panel className="col-span-12" title={`Paper account${ccy !== "USD" ? ` (shown in ${ccy}, held in USD)` : ""}`} right={<Link href="/portfolio" className="text-acc">Portfolio →</Link>}>
        <div className="grid grid-cols-7">
          <Stat label="Equity" value={M(acct?.equity)} />
          <Stat label="Cash" value={M(acct?.cash)} />
          <Stat label="Buying power" value={M(acct?.buying_power)} />
          <Stat label="Day P&L" value={M(acct?.daily_pnl, true)} cls={tone(acct?.daily_pnl)} />
          <Stat label="Unrealised" value={M(acct?.unrealized_pnl, true)} cls={tone(acct?.unrealized_pnl)} />
          <Stat label="Realised (net)" value={M(acct?.realized_pnl_net, true)} cls={tone(acct?.realized_pnl_net)} />
          <Stat label="Total return" value={pct(acct?.total_return_pct)} cls={tone(acct?.total_return_pct)} sub={M(acct?.total_pnl, true)} />
        </div>
      </Panel>

      {error && <div className="col-span-12 panel p-3 text-down">Market data request failed: {error}</div>}

      <Panel className="col-span-7" title="Global indices" bodyClass="overflow-auto">
        <QuoteTable rows={data?.groups["Indices"] || []} />
      </Panel>
      <div className="col-span-5 flex flex-col gap-2">
        <Panel title="Commodities" bodyClass="overflow-auto"><QuoteTable compact rows={data?.groups["Commodities"] || []} /></Panel>
        <Panel title="Crypto" bodyClass="overflow-auto"><QuoteTable compact rows={data?.groups["Crypto"] || []} /></Panel>
      </div>

      <Panel className="col-span-5" title="FX majors" bodyClass="overflow-auto"><QuoteTable compact rows={data?.groups["FX"] || []} /></Panel>

      <Panel className="col-span-4" title="US sector performance" right={<span className="text-faint">SPDR sector ETFs</span>}>
        <div className="p-2 space-y-1">
          {sectors.map((s) => (
            <div key={s.symbol} className="flex items-center gap-2">
              <span className="w-[150px] truncate text-dim">{s.sector}</span>
              <span className="num w-10 text-faint">{s.symbol}</span>
              <div className="flex-1 h-3 relative bg-panel2">
                <div className="absolute top-0 h-3 left-1/2 w-px bg-line2" />
                {s.change_pct !== null && <div className="absolute top-0 h-3" style={{
                  background: s.change_pct >= 0 ? "#16c784" : "#ea3943", width: `${Math.abs(s.change_pct) / maxAbs * 50}%`,
                  left: s.change_pct >= 0 ? "50%" : `${50 - Math.abs(s.change_pct) / maxAbs * 50}%` }} />}
              </div>
              <span className={`num w-14 text-right ${tone(s.change_pct)}`}>{pct(s.change_pct)}</span>
            </div>
          ))}
        </div>
      </Panel>

      <Panel className="col-span-3" title="Market breadth" right={<span className="text-faint">{b?.universe}</span>}>
        {b && (
          <div className="p-3 space-y-3">
            <div className="flex h-4">
              <div className="bg-up" style={{ width: `${b.priced ? b.advancers / b.priced * 100 : 0}%` }} />
              <div className="bg-faint" style={{ width: `${b.priced ? b.unchanged / b.priced * 100 : 0}%` }} />
              <div className="bg-down" style={{ width: `${b.priced ? b.decliners / b.priced * 100 : 0}%` }} />
            </div>
            <div className="grid grid-cols-3 num text-center">
              <div><div className="text-up text-[18px]">{b.advancers}</div><div className="lbl">Adv</div></div>
              <div><div className="text-dim text-[18px]">{b.unchanged}</div><div className="lbl">Unch</div></div>
              <div><div className="text-down text-[18px]">{b.decliners}</div><div className="lbl">Dec</div></div>
            </div>
            <div className="text-faint text-[11px]">A/D ratio {b.decliners ? (b.advancers / b.decliners).toFixed(2) : "—"} · {b.priced} priced. Breadth of the tracked list only, not the whole exchange.</div>
          </div>
        )}
      </Panel>

      <Panel className="col-span-12" title="Heatmap · US large caps by sector" right={<span className="text-faint">colour = % change today</span>}>
        <div className="p-2 grid grid-cols-11 gap-1">
          {Object.entries(bySector).map(([sec, items]) => (
            <div key={sec} className="space-y-1">
              <div className="text-[10px] text-faint truncate uppercase tracking-wide">{sec}</div>
              {items.map((h) => (
                <Link key={h.symbol} href={`/terminal?symbol=${h.symbol}`} title={h.name}
                  className="block px-1.5 py-1.5 num text-[11px]" style={{ background: heat(h.change_pct) }}>
                  <div className="font-semibold">{h.symbol}</div>
                  <div>{h.change_pct === null ? "N/A" : pct(h.change_pct)}</div>
                </Link>
              ))}
            </div>
          ))}
        </div>
      </Panel>
    </div>
  );
}
